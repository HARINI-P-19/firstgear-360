"""Competency tracking. History is append-only (skill_assessments); learner_skills is the current view.

Current score update (exponentially weighted): new = ALPHA * observed + (1 - ALPHA) * previous, ALPHA = 0.6
so recent instructor observations dominate but one bad/good lesson doesn't erase history.
First observation is taken as-is.

Progression levels (1-4), e.g. hill starts: 1 flat-ground clutch control, 2 gentle slope, 3 moderate slope,
4 steep slope. Levels 1->2->3 auto-advance when the score reaches 70 at the current level. Level 4 is never
automatic: an instructor must approve it explicitly.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LearnerSkill, SkillAssessment
from app.models.enums import AssessmentSource, SkillCode

ALPHA = 0.6
ADVANCE_THRESHOLD = 70.0
AUTO_MAX_LEVEL = 3

# Relative importance for driving-test readiness (documented, editable).
SKILL_WEIGHTS: dict[SkillCode, float] = {
    SkillCode.CLUTCH_CONTROL: 1.1, SkillCode.STEERING: 1.0, SkillCode.BRAKING: 1.2, SkillCode.HILL_START: 1.2,
    SkillCode.REVERSE_PARKING: 1.1, SkillCode.PARALLEL_PARKING: 1.0, SkillCode.LANE_DISCIPLINE: 1.0,
    SkillCode.TRAFFIC_AWARENESS: 1.3, SkillCode.ROAD_SIGNS: 0.9, SkillCode.JUNCTION_HANDLING: 1.2,
    SkillCode.VEHICLE_CONTROL: 1.0, SkillCode.NORMAL_ROAD_DRIVING: 0.8,
}
UNASSESSED_SCORE = 50.0  # neutral assumption, always labelled "not yet assessed"
UNASSESSED_CONFIDENCE = 0.4  # unassessed gaps count 40%, so real observations dominate recommendations

LEVEL_LABELS = {
    SkillCode.HILL_START: {1: "Flat-ground clutch control", 2: "Gentle slope", 3: "Moderate slope", 4: "Steep slope (instructor approved)"},
}


def record(db: Session, *, student_id: int, skill: SkillCode, score: float, source: AssessmentSource,
           assessor_user_id: int | None, lesson_id: int | None = None, notes: str | None = None) -> LearnerSkill:
    db.add(SkillAssessment(student_id=student_id, skill=skill, score=score, source=source, assessor_user_id=assessor_user_id,
                           lesson_id=lesson_id, notes=notes))
    cur = db.scalar(select(LearnerSkill).where(LearnerSkill.student_id == student_id, LearnerSkill.skill == skill))
    if cur is None:
        cur = LearnerSkill(student_id=student_id, skill=skill, score=round(score, 1), level=1, assessments_count=1)
        db.add(cur)
    else:
        cur.score = round(ALPHA * score + (1 - ALPHA) * cur.score, 1)
        cur.assessments_count += 1
    if cur.score >= ADVANCE_THRESHOLD and cur.level < AUTO_MAX_LEVEL:
        cur.level += 1
    db.flush()
    return cur


def profile(db: Session, student_id: int) -> dict[SkillCode, dict]:
    rows = {r.skill: r for r in db.scalars(select(LearnerSkill).where(LearnerSkill.student_id == student_id))}
    out = {}
    for code in SkillCode:
        r = rows.get(code)
        out[code] = {"skill": code.value, "score": r.score if r else UNASSESSED_SCORE, "assessed": r is not None,
                     "level": r.level if r else 1, "gap": round(100 - (r.score if r else UNASSESSED_SCORE), 1),
                     "weight": SKILL_WEIGHTS[code], "confidence": 1.0 if r else UNASSESSED_CONFIDENCE,
                     "effective_gap": round((100 - (r.score if r else UNASSESSED_SCORE)) * (1.0 if r else UNASSESSED_CONFIDENCE), 1),
                     "assessments": r.assessments_count if r else 0,
                     "level_label": LEVEL_LABELS.get(code, {}).get(r.level if r else 1)}
    return out
