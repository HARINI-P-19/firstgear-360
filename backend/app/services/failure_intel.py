"""Driving-test failure intelligence (rule-based, explainable).

Sources are kept separate:
  official  = test_results + test_failure_reasons (what the RTO examiner recorded)
  internal  = learner_skills / skill_assessments (instructor observations)
  generated = this module's improvement plan (a recommendation, never a prediction of the RTO outcome)

Priority_i = gap_i * conf_i * weight_i * (1 + 0.25 * failure_severity_i)   (conf_i = 0.4 if never assessed)
   failure_severity_i = sum of severities (1..3) of the skill in the latest failed official test.
A skill is "weak" when its priority >= 30 or it was cited in the latest failure.
Recommended extra lessons = clamp(ceil(sum of weak gaps / 40), 1, 6).
"""
import math
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import rules
from app.core.config import get_settings
from app.models import TestResult
from app.models.enums import SkillCode, TestOutcome, TestType
from app.services import skills as skill_svc

EXERCISES: dict[SkillCode, list[tuple[str, str]]] = {
    SkillCode.CLUTCH_CONTROL: [("Biting-point drill on flat ground (10 reps)", "builds the clutch feel that hill starts and slow manoeuvres depend on"),
                               ("Crawl-in-first-gear without accelerator", "trains fine clutch release without stalling")],
    SkillCode.HILL_START: [("Handbrake hill start on a gentle slope", "practises holding the car with clutch + handbrake before releasing"),
                           ("Progressive slopes: gentle -> moderate", "raises difficulty only as the score improves (levels 2-3)")],
    SkillCode.REVERSE_PARKING: [("Cone bay reversing (both sides)", "isolates reference points and steering-while-reversing"),
                                ("Mirror-only reverse into marked bay", "builds the observation pattern examiners check")],
    SkillCode.PARALLEL_PARKING: [("Parallel park between cones", "practises the 3-step turn pattern at low speed")],
    SkillCode.TRAFFIC_AWARENESS: [("Commentary drive in moderate traffic", "learner calls out hazards so the instructor can verify scanning"),
                                  ("Mirror-signal-manoeuvre checks at every change", "addresses the most common observation faults")],
    SkillCode.JUNCTION_HANDLING: [("Repeated T-junction and roundabout circuit", "repetition of approach, priority and gap judgement")],
    SkillCode.LANE_DISCIPLINE: [("Lane-keeping on a marked arterial road", "practises positioning and lane changes with indicators")],
    SkillCode.ROAD_SIGNS: [("Sign identification walk-through + quiz", "classroom recall of mandatory/cautionary signs")],
    SkillCode.BRAKING: [("Progressive braking to a target line", "smooth stops and controlled emergency stops")],
    SkillCode.STEERING: [("Figure-of-eight (8-track) practice", "hand-over-hand steering at low speed, required in many RTO tests")],
    SkillCode.VEHICLE_CONTROL: [("Slow-speed control circuit", "combined clutch, steering and braking coordination")],
    SkillCode.NORMAL_ROAD_DRIVING: [("Mixed urban drive", "general consolidation")],
}


HILL_PROGRESSION = {
    1: ("Level 1: flat-ground biting point and rolling-start drill", "learner is at level 1; slopes come after the clutch score reaches 70"),
    2: ("Level 2: gentle-slope hill start with handbrake", "learner is at level 2 (gentle slopes)"),
    3: ("Level 3: moderate-slope hill start", "learner is at level 3 (moderate slopes)"),
    4: ("Level 4: steep-slope hill start under supervision", "instructor approved level 4"),
}


def failure_boost(db: Session, student_id: int) -> dict[SkillCode, float]:
    """1 + 0.25 * severity for skills cited in the latest failed official driving test."""
    latest = db.scalars(select(TestResult).where(TestResult.student_id == student_id, TestResult.test_type == TestType.DRIVING)
                        .order_by(TestResult.attempt_no.desc())).first()
    if latest is None or latest.outcome != TestOutcome.FAIL:
        return {}
    sev: dict[SkillCode, int] = {}
    for fr in latest.failure_reasons:
        sev[fr.skill] = sev.get(fr.skill, 0) + fr.severity
    return {k: 1 + 0.25 * v for k, v in sev.items()}


def analyze(db: Session, student_id: int) -> dict:
    results = list(db.scalars(select(TestResult).where(TestResult.student_id == student_id).order_by(TestResult.test_date, TestResult.attempt_no)))
    driving = [r for r in results if r.test_type == TestType.DRIVING]
    latest_fail = next((r for r in reversed(driving) if r.outcome == TestOutcome.FAIL), None)
    severity: dict[SkillCode, int] = {}
    if latest_fail:
        for fr in latest_fail.failure_reasons:
            severity[fr.skill] = severity.get(fr.skill, 0) + fr.severity
    prof = skill_svc.profile(db, student_id)
    ranked = []
    for code, s in prof.items():
        pr = s["effective_gap"] * s["weight"] * (1 + 0.25 * severity.get(code, 0))
        weak = pr >= 30 or code in severity
        ranked.append({**s, "priority": round(pr, 1), "cited_in_test": code in severity, "weak": weak})
    ranked.sort(key=lambda r: -r["priority"])
    weak = [r for r in ranked if r["weak"]]
    plan = []
    for r in weak[:5]:
        code = SkillCode(r["skill"])
        why_bits = [f"gap {r['gap']:.0f}/100" + ("" if r["assessed"] else " (not yet assessed, assumed 50, low confidence)")]
        if r["cited_in_test"]:
            why_bits.append("cited by the RTO examiner in the latest failed test")
        exercises = list(EXERCISES[code])
        if code == SkillCode.HILL_START:  # progression-aware: never jump past the learner's current level
            lvl = r["level"]
            exercises = [HILL_PROGRESSION[lvl]] + [e for e in exercises if lvl >= 2 or "slope" not in e[0].lower()]
        plan.append({"skill": r["skill"], "priority": r["priority"], "level": r["level"], "level_label": r.get("level_label"),
                     "exercises": [{"exercise": e, "why": f"{w}; recommended because " + ", ".join(why_bits)} for e, w in exercises]})
    gap_sum = sum(r["gap"] for r in weak)
    extra = max(1, min(6, math.ceil(gap_sum / 40))) if weak else 0
    retest = None
    if latest_fail:
        retest = latest_fail.retest_eligible_on or (latest_fail.test_date + timedelta(days=rules.get("retest_wait_days")))
    return {
        "official_results": [{"id": r.id, "test_type": r.test_type.value, "attempt_no": r.attempt_no, "test_date": r.test_date,
                              "outcome": r.outcome.value, "rto_office": r.rto_office, "examiner_remarks": r.examiner_remarks,
                              "failure_reasons": [{"skill": f.skill.value, "severity": f.severity, "description": f.description}
                                                  for f in r.failure_reasons]} for r in results],
        "internal_competencies": ranked,
        "recommendation": {"generated_by": "rule-based engine (see docs/ALGORITHMS.md)",
                           "weak_skills": [r["skill"] for r in weak], "plan": plan, "recommended_extra_lessons": extra,
                           "retest_eligible_on": retest,
                           "disclaimer": "Recommendations target observed gaps; they do not predict the official test outcome."},
    }
