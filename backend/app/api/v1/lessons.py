from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ANY, OFFICE, TEACHING, ensure_student_access, get_or_404, instructor_of, is_office, require_roles, student_of
from app.core.time import local_tz, now_utc, to_local
from app.models import Enrollment, Instructor, Lesson, LessonAttendance, LessonFeedback, SkillAssessment, User, Vehicle
from app.models.enums import AllocationSource, AssessmentSource, CancelCategory, FleetStatus, LessonStatus, QueueSource, RoleName, SkillCode
from app.schemas.common import LessonOut
from app.services import booking, leave as leave_svc, skills as skill_svc
from app.services.audit import audit, notify

router = APIRouter(prefix="/lessons", tags=["lessons"])


def _aware(v: datetime) -> datetime:
    return v if v.tzinfo else v.replace(tzinfo=local_tz())


class LessonIn(BaseModel):
    enrollment_id: int
    instructor_id: int
    vehicle_id: int
    start_at: datetime
    allow_extra: bool = Field(False, description="Book beyond the course allowance as a billed extra lesson")
    support_notes: str | None = Field(default=None, max_length=500)

    @field_validator("start_at")
    @classmethod
    def tz_aware(cls, v: datetime) -> datetime:
        return _aware(v)


def save_lesson(db: Session, l: Lesson) -> None:
    db.add(l)
    try:
        db.flush()
    except IntegrityError as e:
        db.rollback()
        if "overlap" in str(e.orig):
            raise HTTPException(409, "Booking conflict: instructor, vehicle or student is already booked at that time")
        raise


def book(db: Session, body: LessonIn, user: User, source: AllocationSource = AllocationSource.MANUAL) -> Lesson:
    e = get_or_404(db, Enrollment, body.enrollment_id)
    ensure_student_access(db, user, e.student_id)
    i, v = get_or_404(db, Instructor, body.instructor_id), get_or_404(db, Vehicle, body.vehicle_id)
    end, errs = booking.validate_booking(db, e, i, v, body.start_at)
    if errs:
        raise HTTPException(409, {"message": "Booking violates hard constraints", "violations": errs})
    cd = booking.lesson_countdown(db, e)
    is_extra = False
    if cd.remaining <= 0:
        if not body.allow_extra:
            raise HTTPException(402, {"message": "No lessons remaining in this course",
                                      "extra_lesson_price": str(booking.extra_lesson_price(e.course))})
        if user.role_name == RoleName.STUDENT:
            raise HTTPException(403, "Please ask the office to add extra lessons")
        e.extra_lessons_purchased += 1
        is_extra = True
    s = e.student
    l = Lesson(enrollment_id=e.id, student_id=e.student_id, instructor_id=i.id, vehicle_id=v.id, start_at=body.start_at,
               end_at=end, is_extra=is_extra, allocation_source=source, created_by=user.id, support_notes=body.support_notes,
               pickup_lat=s.pickup_lat if s.needs_pickup else None, pickup_lng=s.pickup_lng if s.needs_pickup else None)
    save_lesson(db, l)
    audit(db, user.id, "lesson.booked", "lesson", l.id, source=source.value, extra=is_extra)
    if i.user_id:
        notify(db, user_id=i.user_id, kind="LESSON_BOOKED", title="New lesson assigned",
               body=f"{s.full_name} at {to_local(l.start_at):%d %b %H:%M} in {v.code}", entity_type="lesson", entity_id=l.id)
    return l


@router.post("", response_model=LessonOut, status_code=201)
def create_lesson(body: LessonIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    if user.role_name == RoleName.INSTRUCTOR:
        raise HTTPException(403, "Instructors cannot book lessons")
    l = book(db, body, user)
    db.commit()
    db.refresh(l)
    return LessonOut.of(l)


@router.get("", response_model=list[LessonOut])
def list_lessons(day: date | None = None, date_from: date | None = None, date_to: date | None = None,
                 instructor_id: int | None = None, student_id: int | None = None, vehicle_id: int | None = None,
                 status: LessonStatus | None = None, mine: bool = False, limit: int = Query(200, ge=1, le=1000),
                 db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    q = select(Lesson)
    tz = local_tz()
    if day:
        date_from = date_to = day
    if date_from:
        q = q.where(Lesson.start_at >= datetime.combine(date_from, datetime.min.time(), tz))
    if date_to:
        q = q.where(Lesson.start_at < datetime.combine(date_to + timedelta(days=1), datetime.min.time(), tz))
    if user.role_name == RoleName.STUDENT:
        me = student_of(db, user)
        q = q.where(Lesson.student_id == (me.id if me else -1))
    elif user.role_name == RoleName.INSTRUCTOR:  # instructors see their own schedule only
        me = instructor_of(db, user)
        q = q.where(Lesson.instructor_id == (me.id if me else -1))
    for col, val in ((Lesson.instructor_id, instructor_id), (Lesson.student_id, student_id), (Lesson.vehicle_id, vehicle_id), (Lesson.status, status)):
        if val is not None:
            q = q.where(col == val)
    return [LessonOut.of(l) for l in db.scalars(q.order_by(Lesson.start_at).limit(limit))]


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=200)
    school_fault: bool = Field(False, description="Office only: school-side cancellation. Never counted as used; "
                                                   "the learner joins the recovery queue at priority 2.")


@router.post("/{lesson_id}/cancel", response_model=LessonOut)
def cancel(lesson_id: int, body: CancelIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    l = get_or_404(db, Lesson, lesson_id)
    ensure_student_access(db, user, l.student_id)
    if user.role_name == RoleName.INSTRUCTOR:
        raise HTTPException(403, "Instructors report a learner's absence through Leave Management")
    if body.school_fault and not is_office(user):
        raise HTTPException(403, "Only the office can record a school-side cancellation")
    if l.status != LessonStatus.SCHEDULED:
        raise HTTPException(409, f"Lesson is {l.status.value}")
    if l.start_at <= now_utc():
        raise HTTPException(409, "Lesson has already started; mark attendance instead")
    l.status = LessonStatus.CANCELLED if body.school_fault else booking.cancellation_outcome(l)
    l.cancelled_at, l.cancel_reason = now_utc(), body.reason
    l.cancel_category = (CancelCategory.SCHOOL if body.school_fault else CancelCategory.STUDENT).value
    db.flush()
    audit(db, user.id, "lesson.cancelled", "lesson", l.id, outcome=l.status.value, reason=body.reason, school_fault=body.school_fault)
    if body.school_fault:
        leave_svc.enqueue(db, db.get(Enrollment, l.enrollment_id), QueueSource.SCHOOL_MISSED, user.id, missed_lesson_id=l.id,
                          note=body.reason)
    # the freed slot goes to the recovery queue (sick-leave learners first)
    leave_svc.release_slot(db, start=l.start_at, end=l.end_at, instructor_id=l.instructor_id, vehicle_id=l.vehicle_id,
                           released_from_lesson_id=l.id, exclude_student_ids={l.student_id})
    if l.instructor.user_id:
        notify(db, user_id=l.instructor.user_id, kind="LESSON_CANCELLED", title="Lesson cancelled",
               body=f"{l.student.full_name} {to_local(l.start_at):%d %b %H:%M}" + (" (late: counted as used)" if l.status == LessonStatus.LATE_CANCELLED else ""),
               entity_type="lesson", entity_id=l.id)
    db.commit()
    return LessonOut.of(l)


class RescheduleIn(BaseModel):
    start_at: datetime
    instructor_id: int | None = None
    vehicle_id: int | None = None
    @field_validator("start_at")
    @classmethod
    def tz_aware(cls, v: datetime) -> datetime:
        return _aware(v)


@router.post("/{lesson_id}/reschedule", response_model=LessonOut)
def reschedule(lesson_id: int, body: RescheduleIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    """Manual override / reschedule. A reschedule with < 3h notice is treated like a late cancellation."""
    l = get_or_404(db, Lesson, lesson_id)
    ensure_student_access(db, user, l.student_id)
    if user.role_name == RoleName.INSTRUCTOR:
        raise HTTPException(403, "Ask the office to reschedule")
    if l.status != LessonStatus.SCHEDULED:
        raise HTTPException(409, f"Lesson is {l.status.value}")
    if booking.cancellation_outcome(l) == LessonStatus.LATE_CANCELLED and user.role_name == RoleName.STUDENT:
        raise HTTPException(409, "Less than 3 hours to the lesson: please contact the office (late changes count as a used lesson)")
    e = db.get(Enrollment, l.enrollment_id)
    i = get_or_404(db, Instructor, body.instructor_id or l.instructor_id)
    v = get_or_404(db, Vehicle, body.vehicle_id or l.vehicle_id)
    end, errs = booking.validate_booking(db, e, i, v, body.start_at, exclude_ids=(l.id,))
    if errs:
        raise HTTPException(409, {"message": "Reschedule violates hard constraints", "violations": errs})
    old = {"start_at": l.start_at.isoformat(), "instructor_id": l.instructor_id, "vehicle_id": l.vehicle_id}
    l.start_at, l.end_at, l.instructor_id, l.vehicle_id = body.start_at, end, i.id, v.id
    l.allocation_source = AllocationSource.MANUAL
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Booking conflict at the new time")
    audit(db, user.id, "lesson.rescheduled", "lesson", l.id, old=old)
    db.commit()
    db.refresh(l)
    return LessonOut.of(l)


class SkillScoreIn(BaseModel):
    skill: SkillCode
    score: float = Field(ge=0, le=100)
    notes: str | None = Field(default=None, max_length=300)


class AttendanceIn(BaseModel):
    attended: bool
    km_driven: float | None = Field(default=None, ge=0, le=300)
    summary: str | None = Field(default=None, max_length=2000)
    observations: str | None = Field(default=None, max_length=2000)
    weaknesses: str | None = Field(default=None, max_length=1000)
    recommended_practice: str | None = Field(default=None, max_length=1000)
    skills: list[SkillScoreIn] = Field(default_factory=list, max_length=12)


@router.post("/{lesson_id}/attendance", response_model=LessonOut)
def mark_attendance(lesson_id: int, body: AttendanceIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    """Closes a lesson: attendance, optional feedback and skill assessments in one transaction."""
    l = get_or_404(db, Lesson, lesson_id)
    if user.role_name == RoleName.INSTRUCTOR:
        me = instructor_of(db, user)
        if not me or me.id != l.instructor_id:
            raise HTTPException(403, "Not your lesson")
    if l.status != LessonStatus.SCHEDULED:
        raise HTTPException(409, f"Lesson is {l.status.value}")
    if l.start_at > now_utc() + timedelta(minutes=15):
        raise HTTPException(409, "Lesson has not started yet")
    if len({s.skill for s in body.skills}) != len(body.skills):
        raise HTTPException(422, "Each skill may be assessed once per lesson")
    if body.skills and not body.attended:
        raise HTTPException(422, "Cannot assess skills for a lesson the learner did not attend")
    l.status = LessonStatus.COMPLETED if body.attended else LessonStatus.NO_SHOW
    db.add(LessonAttendance(lesson_id=l.id, attended=body.attended, marked_by=user.id, km_driven=body.km_driven))
    if body.summary or body.observations or body.weaknesses or body.recommended_practice:
        db.add(LessonFeedback(lesson_id=l.id, instructor_id=l.instructor_id, summary=body.summary or "",
                              observations=body.observations, weaknesses=body.weaknesses,
                              recommended_practice=body.recommended_practice))
    for s in body.skills:
        skill_svc.record(db, student_id=l.student_id, skill=s.skill, score=s.score, source=AssessmentSource.INSTRUCTOR,
                         assessor_user_id=user.id, lesson_id=l.id, notes=s.notes)
    if body.km_driven:
        l.vehicle.odometer_km += int(round(body.km_driven))
    if l.vehicle.fleet_status in (FleetStatus.ON_LESSON, FleetStatus.ASSIGNED):
        l.vehicle.fleet_status = FleetStatus.RETURNING
    audit(db, user.id, "lesson.attendance", "lesson", l.id, attended=body.attended, skills=len(body.skills))
    db.commit()
    return LessonOut.of(l)


@router.get("/{lesson_id}")
def lesson_detail(lesson_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    """One lesson with attendance, instructor feedback and the skill scores recorded in it."""
    l = get_or_404(db, Lesson, lesson_id)
    ensure_student_access(db, user, l.student_id)
    if user.role_name == RoleName.INSTRUCTOR:
        me = instructor_of(db, user)
        if not me or me.id != l.instructor_id:
            raise HTTPException(403, "Not your lesson")
    att = db.scalar(select(LessonAttendance).where(LessonAttendance.lesson_id == l.id))
    fb = db.scalar(select(LessonFeedback).where(LessonFeedback.lesson_id == l.id))
    scores = db.scalars(select(SkillAssessment).where(SkillAssessment.lesson_id == l.id).order_by(SkillAssessment.skill)).all()
    return {"lesson": LessonOut.of(l).model_dump(mode="json"),
            "attendance": {"attended": att.attended, "km_driven": att.km_driven, "marked_at": att.marked_at} if att else None,
            "feedback": {"summary": fb.summary, "observations": fb.observations, "weaknesses": fb.weaknesses,
                         "recommended_practice": fb.recommended_practice} if fb else None,
            "skills": [{"skill": a.skill.value, "score": a.score, "notes": a.notes} for a in scores]}


class FeedbackIn(BaseModel):
    summary: str = Field(min_length=3, max_length=2000)
    observations: str | None = Field(default=None, max_length=2000)
    weaknesses: str | None = Field(default=None, max_length=1000)
    recommended_practice: str | None = Field(default=None, max_length=1000)


@router.put("/{lesson_id}/feedback")
def save_feedback(lesson_id: int, body: FeedbackIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    """Structured lesson feedback for a completed lesson (the lesson's instructor, or management)."""
    l = get_or_404(db, Lesson, lesson_id)
    if user.role_name == RoleName.INSTRUCTOR:
        me = instructor_of(db, user)
        if not me or me.id != l.instructor_id:
            raise HTTPException(403, "Not your lesson")
    if l.status != LessonStatus.COMPLETED:
        raise HTTPException(409, "Feedback can be recorded for completed lessons only")
    fb = db.scalar(select(LessonFeedback).where(LessonFeedback.lesson_id == l.id))
    if fb is None:
        fb = LessonFeedback(lesson_id=l.id, instructor_id=l.instructor_id, summary=body.summary)
        db.add(fb)
    for k, v in body.model_dump().items():
        setattr(fb, k, v)
    audit(db, user.id, "lesson.feedback", "lesson", l.id)
    if l.student.user_id:
        notify(db, user_id=l.student.user_id, kind="LESSON_FEEDBACK", title="New feedback from your instructor",
               body=body.summary[:140], entity_type="lesson", entity_id=l.id)
    db.commit()
    return {"lesson_id": l.id, **body.model_dump()}
