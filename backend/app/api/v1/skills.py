from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core import rules
from app.core.deps import ANY, OFFICE, TEACHING, ensure_student_access, get_or_404, require_roles
from app.models import LearnerSkill, SkillAssessment, Student, TestFailureReason, TestResult, User
from app.models.enums import AssessmentSource, SkillCode, TestOutcome, TestType
from app.services import skills as skill_svc, failure_intel
from app.services.audit import audit

router = APIRouter(tags=["skills & tests"])


class AssessmentIn(BaseModel):
    student_id: int
    skill: SkillCode
    score: float = Field(ge=0, le=100)
    lesson_id: int | None = None
    notes: str | None = Field(default=None, max_length=300)
    source: AssessmentSource = AssessmentSource.INSTRUCTOR


@router.post("/skills/assessment", status_code=201)
def add_assessment(body: AssessmentIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    get_or_404(db, Student, body.student_id)
    ensure_student_access(db, user, body.student_id)  # instructors: only learners they teach
    if body.source == AssessmentSource.RTO_DERIVED:
        raise HTTPException(422, "Official RTO results are recorded through /tests/results")
    if body.source != AssessmentSource.INSTRUCTOR:
        raise HTTPException(422, "Only instructor assessments can be recorded through the API; demo data comes from the seed script")
    cur = skill_svc.record(db, student_id=body.student_id, skill=body.skill, score=body.score, source=body.source,
                           assessor_user_id=user.id, lesson_id=body.lesson_id, notes=body.notes)
    audit(db, user.id, "skill.assessed", "student", body.student_id, skill=body.skill.value, score=body.score)
    db.commit()
    return {"skill": cur.skill.value, "score": cur.score, "level": cur.level, "assessments": cur.assessments_count}


@router.get("/skills/{student_id}")
def get_skills(student_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    ensure_student_access(db, user, student_id)
    get_or_404(db, Student, student_id)
    prof = skill_svc.profile(db, student_id)
    hist = db.scalars(select(SkillAssessment).where(SkillAssessment.student_id == student_id).order_by(SkillAssessment.assessed_at)).all()
    return {"student_id": student_id, "skills": list(prof.values()),
            "history": [{"skill": h.skill.value, "score": h.score, "source": h.source.value, "lesson_id": h.lesson_id,
                         "notes": h.notes, "assessed_at": h.assessed_at} for h in hist],
            "method": f"EWMA alpha={skill_svc.ALPHA}; levels auto-advance at {skill_svc.ADVANCE_THRESHOLD} up to {skill_svc.AUTO_MAX_LEVEL}; level 4 needs instructor approval"}


class LevelIn(BaseModel):
    skill: SkillCode
    level: int = Field(ge=1, le=4)


@router.post("/skills/{student_id}/level")
def set_level(student_id: int, body: LevelIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    """Instructor approval for progression (required for level 4, e.g. steep hill starts)."""
    ensure_student_access(db, user, student_id)
    ls = db.scalar(select(LearnerSkill).where(LearnerSkill.student_id == student_id, LearnerSkill.skill == body.skill))
    if ls is None:
        raise HTTPException(409, "Assess the skill at least once before setting a level")
    if body.level == 4 and ls.score < skill_svc.ADVANCE_THRESHOLD:
        raise HTTPException(409, f"Level 4 requires a score of at least {skill_svc.ADVANCE_THRESHOLD} (current {ls.score})")
    old = ls.level
    ls.level, ls.level_approved_by = body.level, user.id
    audit(db, user.id, "skill.level_set", "student", student_id, skill=body.skill.value, old=old, new=body.level)
    db.commit()
    return {"skill": ls.skill.value, "level": ls.level, "score": ls.score}


# ---------- official RTO tests ----------
class FailureReasonIn(BaseModel):
    skill: SkillCode
    severity: int = Field(2, ge=1, le=3)
    description: str | None = Field(default=None, max_length=300)


class TestResultIn(BaseModel):
    student_id: int
    enrollment_id: int | None = None
    test_type: TestType
    test_date: date
    outcome: TestOutcome
    rto_office: str | None = Field(default=None, max_length=80)
    examiner_remarks: str | None = Field(default=None, max_length=1000)
    failure_reasons: list[FailureReasonIn] = Field(default_factory=list, max_length=12)
    retest_scheduled_on: date | None = None


@router.post("/tests/results", status_code=201)
def record_result(body: TestResultIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    """Official RTO outcome: recorded by the office from the RTO's result, never by an instructor or a model."""
    from datetime import timedelta
    from app.models import TestBooking
    from app.models.enums import TestBookingStatus
    get_or_404(db, Student, body.student_id)
    if body.test_date > date.today():
        raise HTTPException(422, "Test date cannot be in the future")
    if body.outcome != TestOutcome.FAIL and body.failure_reasons:
        raise HTTPException(422, "Failure reasons only apply to failed tests")
    if body.outcome == TestOutcome.FAIL and body.test_type == TestType.DRIVING and not body.failure_reasons:
        raise HTTPException(422, "Record at least one failure reason for a failed driving test")
    attempts = db.scalars(select(TestResult).where(TestResult.student_id == body.student_id, TestResult.test_type == body.test_type)).all()
    if any(a.outcome == TestOutcome.PASS for a in attempts):
        raise HTTPException(409, "Student already passed this test")
    retest = body.test_date + timedelta(days=rules.get("retest_wait_days")) if body.outcome == TestOutcome.FAIL else None
    if body.retest_scheduled_on and retest and body.retest_scheduled_on < retest:
        raise HTTPException(422, f"Retest cannot be before {retest}")
    r = TestResult(student_id=body.student_id, enrollment_id=body.enrollment_id, test_type=body.test_type,
                   attempt_no=len(attempts) + 1, test_date=body.test_date, outcome=body.outcome, rto_office=body.rto_office,
                   examiner_remarks=body.examiner_remarks, retest_eligible_on=retest, retest_scheduled_on=body.retest_scheduled_on,
                   recorded_by=user.id, failure_reasons=[TestFailureReason(**f.model_dump()) for f in body.failure_reasons])
    db.add(r)
    db.flush()
    bk = db.scalar(select(TestBooking).where(TestBooking.student_id == body.student_id, TestBooking.test_type == body.test_type,
                                             TestBooking.scheduled_on == body.test_date, TestBooking.status == TestBookingStatus.BOOKED))
    if bk:
        bk.status, bk.test_result_id = TestBookingStatus.ATTENDED, r.id
    audit(db, user.id, "test.recorded", "test_result", r.id, outcome=body.outcome.value, attempt=r.attempt_no)
    db.commit()
    return {"id": r.id, "attempt_no": r.attempt_no, "outcome": r.outcome.value, "retest_eligible_on": r.retest_eligible_on}


class AnalyzeIn(BaseModel):
    student_id: int


@router.post("/tests/analyze")
def analyze(body: AnalyzeIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    ensure_student_access(db, user, body.student_id)
    get_or_404(db, Student, body.student_id)
    return failure_intel.analyze(db, body.student_id)


@router.get("/tests/insights")
def cohort_insights(db: Session = Depends(get_db), _: User = Depends(require_roles(*TEACHING))):
    """School-wide failure patterns (counts only; no prediction)."""
    from sqlalchemy import func
    rows = db.execute(select(TestFailureReason.skill, func.count(), func.avg(TestFailureReason.severity))
                      .group_by(TestFailureReason.skill).order_by(func.count().desc())).all()
    driving = db.scalars(select(TestResult).where(TestResult.test_type == TestType.DRIVING)).all()
    first = [r for r in driving if r.attempt_no == 1 and r.outcome != TestOutcome.ABSENT]
    return {"failure_reasons": [{"skill": s.value, "count": c, "avg_severity": round(float(a), 2)} for s, c, a in rows],
            "driving_tests": len(driving), "first_attempts": len(first),
            "first_attempt_pass_rate": round(100 * sum(r.outcome == TestOutcome.PASS for r in first) / len(first), 1) if first else None}


@router.get("/tests/results")
def list_results(student_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    """Official RTO results only (internal assessments live under /skills)."""
    ensure_student_access(db, user, student_id)
    rows = db.scalars(select(TestResult).where(TestResult.student_id == student_id).order_by(TestResult.test_date.desc(), TestResult.id.desc()))
    return [{"id": r.id, "test_type": r.test_type.value, "attempt_no": r.attempt_no, "test_date": r.test_date, "outcome": r.outcome.value,
             "rto_office": r.rto_office, "examiner_remarks": r.examiner_remarks, "retest_eligible_on": r.retest_eligible_on,
             "retest_scheduled_on": r.retest_scheduled_on, "source": "OFFICIAL_RTO",
             "failure_reasons": [{"skill": f.skill.value, "severity": f.severity, "description": f.description} for f in r.failure_reasons]}
            for r in rows]
