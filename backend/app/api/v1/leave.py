"""Leave & recovery: learner sick leave, the slot recovery queue, replacement-slot offers, instructor leave."""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import (ANY, OFFICE, TEACHING, ensure_student_access, get_or_404, instructor_of, is_office, require_instructor,
                           require_roles, student_of)
from app.core.time import local_tz, now_utc, to_local
from app.models import (Enrollment, Instructor, InstructorLeaveRequest, Lesson, SickLeaveRequest, SlotOffer, SlotRecoveryEntry, Student,
                        User, Vehicle)
from app.models.enums import (AllocationSource, EnrollmentStatus, LeaveStatus, LessonStatus, OfferStatus, QueueSource, QueueStatus,
                              RoleName, SickLeaveMethod)
from app.schemas.common import LessonOut
from app.services import leave as svc

router = APIRouter(prefix="/leave", tags=["leave & recovery"])


# ------------------------------------------------------------------ output helpers
def sick_out(db: Session, r: SickLeaveRequest) -> dict:
    l = db.get(Lesson, r.lesson_id)
    who = db.get(User, r.reported_by) if r.reported_by else None
    return {"id": r.id, "student_id": r.student_id, "student_name": l.student.full_name, "lesson_id": l.id, "lesson_start": l.start_at,
            "lesson_status": l.status.value, "instructor_name": l.instructor.full_name, "vehicle_code": l.vehicle.code,
            "method": r.method.value, "reported_by_name": who.full_name if who else None, "reason": r.reason, "details": r.details,
            "status": r.status.value, "charged": r.charged, "decision_note": r.decision_note, "decided_at": r.decided_at,
            "created_at": r.created_at}


def entry_out(db: Session, e: SlotRecoveryEntry, position: int | None = None) -> dict:
    enr = db.get(Enrollment, e.enrollment_id)
    return {"id": e.id, "student_id": e.student_id, "student_name": enr.student.full_name, "enrollment_id": e.enrollment_id,
            "course": enr.course.name, "vehicle_type": enr.course.vehicle_type.value, "source": e.source.value, "priority": e.priority,
            "status": e.status.value, "position": position, "preferred_hours": e.preferred_hours, "note": e.note,
            "missed_lesson_id": e.missed_lesson_id, "booked_lesson_id": e.booked_lesson_id, "created_at": e.created_at,
            "waiting_days": (now_utc() - e.created_at).days}


def offer_out(db: Session, o: SlotOffer) -> dict:
    e = db.get(SlotRecoveryEntry, o.queue_entry_id)
    i, v = db.get(Instructor, o.instructor_id), db.get(Vehicle, o.vehicle_id)
    return {"id": o.id, "slot_group": o.slot_group, "queue_entry_id": e.id, "student_id": e.student_id,
            "student_name": db.get(Student, e.student_id).full_name, "priority": e.priority, "start_at": o.start_at, "end_at": o.end_at,
            "instructor_id": i.id, "instructor_name": i.full_name, "vehicle_id": v.id, "vehicle_code": v.code, "status": o.status.value,
            "expires_at": o.expires_at, "responded_at": o.responded_at, "lesson_id": o.lesson_id, "sms_status": o.sms_status}


def ileave_out(db: Session, r: InstructorLeaveRequest) -> dict:
    i = db.get(Instructor, r.instructor_id)
    lessons = svc.reallocation.affected_lessons(db, instructor_id=i.id, window=svc.window_of(r.start_date, r.end_date)) \
        if r.status in (LeaveStatus.PENDING, LeaveStatus.APPROVED) else []
    return {"id": r.id, "instructor_id": i.id, "instructor_name": i.full_name, "start_date": r.start_date, "end_date": r.end_date,
            "reason": r.reason, "details": r.details, "status": r.status.value, "decision_note": r.decision_note, "decided_at": r.decided_at,
            "proposal_id": r.proposal_id, "lessons_still_assigned": len(lessons), "created_at": r.created_at}


# ------------------------------------------------------------------ learner sick leave
class SickIn(BaseModel):
    lesson_id: int
    reason: str = Field(min_length=3, max_length=200)
    details: str | None = Field(default=None, max_length=1000)


@router.post("/sick", status_code=201)
def report_sick(body: SickIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    """Method A: the learner in the portal. Method B: the learner's instructor on their behalf. Office: phone / walk-in."""
    l = get_or_404(db, Lesson, body.lesson_id)
    if user.role_name == RoleName.STUDENT:
        ensure_student_access(db, user, l.student_id)
        method = SickLeaveMethod.PORTAL
    elif user.role_name == RoleName.INSTRUCTOR:
        me = instructor_of(db, user)
        if not me or me.id != l.instructor_id:
            raise HTTPException(403, "You can report absence only for your own lessons")
        method = SickLeaveMethod.VIA_INSTRUCTOR
    else:
        method = SickLeaveMethod.OFFICE
    r = svc.submit_sick_leave(db, l, method, body.reason.strip(), body.details, user)
    db.commit()
    return sick_out(db, r)


@router.get("/sick")
def list_sick(status: LeaveStatus | None = None, limit: int = Query(200, ge=1, le=500), db: Session = Depends(get_db),
              user: User = Depends(require_roles(*ANY))):
    q = select(SickLeaveRequest).order_by(SickLeaveRequest.id.desc())
    if user.role_name == RoleName.STUDENT:
        me = student_of(db, user)
        q = q.where(SickLeaveRequest.student_id == (me.id if me else -1))
    elif user.role_name == RoleName.INSTRUCTOR:
        me = instructor_of(db, user)
        q = q.join(Lesson, Lesson.id == SickLeaveRequest.lesson_id).where(Lesson.instructor_id == (me.id if me else -1))
    if status:
        q = q.where(SickLeaveRequest.status == status)
    return [sick_out(db, r) for r in db.scalars(q.limit(limit))]


class DecideIn(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=300)


@router.post("/sick/{request_id}/decide")
def decide_sick(request_id: int, body: DecideIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    svc.expire_offers(db)
    r = svc.decide_sick_leave(db, get_or_404(db, SickLeaveRequest, request_id), body.approve, body.note, user)
    db.commit()
    return sick_out(db, r)


@router.post("/sick/{request_id}/withdraw")
def withdraw_sick(request_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    r = get_or_404(db, SickLeaveRequest, request_id)
    if not is_office(user) and r.reported_by != user.id:
        ensure_student_access(db, user, r.student_id)
        if user.role_name != RoleName.STUDENT:
            raise HTTPException(403, "Only the reporter, the learner or the office can withdraw this request")
    svc.cancel_sick_leave(db, r, user)
    db.commit()
    return sick_out(db, r)


# ------------------------------------------------------------------ recovery queue
@router.get("/queue")
def list_queue(include_closed: bool = False, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    svc.expire_offers(db)
    db.commit()
    ordered = list(db.scalars(svc.queue_order(db)))
    position = {e.id: k + 1 for k, e in enumerate(ordered)}
    if user.role_name == RoleName.STUDENT:
        me = student_of(db, user)
        q = select(SlotRecoveryEntry).where(SlotRecoveryEntry.student_id == (me.id if me else -1)).order_by(SlotRecoveryEntry.id.desc())
        return [entry_out(db, e, position.get(e.id)) for e in db.scalars(q.limit(20))]
    if not is_office(user):
        raise HTTPException(403, "The recovery queue is managed by the office")
    rows = [entry_out(db, e, position[e.id]) for e in ordered]
    if include_closed:
        closed = db.scalars(select(SlotRecoveryEntry).where(SlotRecoveryEntry.status.in_([QueueStatus.BOOKED, QueueStatus.CANCELLED]))
                            .order_by(SlotRecoveryEntry.updated_at.desc()).limit(100))
        rows += [entry_out(db, e) for e in closed]
    return rows


class JoinIn(BaseModel):
    enrollment_id: int
    source: QueueSource = QueueSource.WAITLIST
    preferred_hours: list[int] | None = Field(default=None, max_length=14)
    note: str | None = Field(default=None, max_length=300)

    @field_validator("preferred_hours")
    @classmethod
    def hours(cls, v):
        if v is not None and any(h < 0 or h > 23 for h in v):
            raise ValueError("Hours must be 0-23")
        return sorted(set(v)) if v else None


@router.post("/queue", status_code=201)
def join_queue(body: JoinIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    """Learners join the normal waiting list (priority 3) for an earlier slot. The office can also add a
    school-side missed lesson (priority 2). Sick-leave entries are created automatically on approval."""
    e = get_or_404(db, Enrollment, body.enrollment_id)
    ensure_student_access(db, user, e.student_id)
    if user.role_name == RoleName.INSTRUCTOR:
        raise HTTPException(403, "Ask the office to add a learner to the queue")
    if body.source == QueueSource.SICK_LEAVE:
        raise HTTPException(422, "Sick-leave entries are created when sick leave is approved")
    if body.source != QueueSource.WAITLIST and not is_office(user):
        raise HTTPException(403, "Only the office can record a school-side missed lesson")
    from app.services import booking
    if booking.lesson_countdown(db, e).remaining <= 0:
        raise HTTPException(409, "No lessons remaining on this course")
    entry = svc.enqueue(db, e, body.source, user.id, preferred_hours=body.preferred_hours, note=body.note)
    db.commit()
    return entry_out(db, entry)


class BookIn(BaseModel):
    start_at: datetime
    instructor_id: int
    vehicle_id: int

    @field_validator("start_at")
    @classmethod
    def aware(cls, v: datetime) -> datetime:
        return v if v.tzinfo else v.replace(tzinfo=local_tz())


@router.post("/queue/{entry_id}/book", response_model=LessonOut, status_code=201)
def book_replacement(entry_id: int, body: BookIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    e = get_or_404(db, SlotRecoveryEntry, entry_id)
    ensure_student_access(db, user, e.student_id)
    if user.role_name == RoleName.INSTRUCTOR:
        raise HTTPException(403, "Ask the office to book replacement lessons")
    l = svc.book_from_queue(db, e, body.start_at, body.instructor_id, body.vehicle_id, user)
    db.commit()
    db.refresh(l)
    return LessonOut.of(l)


@router.post("/queue/{entry_id}/cancel")
def leave_queue(entry_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    e = get_or_404(db, SlotRecoveryEntry, entry_id)
    ensure_student_access(db, user, e.student_id)
    if user.role_name == RoleName.INSTRUCTOR:
        raise HTTPException(403, "Not allowed")
    svc.cancel_entry(db, e, user)
    db.commit()
    return entry_out(db, e)


# ------------------------------------------------------------------ offers
@router.get("/offers")
def list_offers(open_only: bool = False, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    svc.expire_offers(db)
    db.commit()
    q = select(SlotOffer).order_by(SlotOffer.id.desc())
    if user.role_name == RoleName.STUDENT:
        me = student_of(db, user)
        q = q.join(SlotRecoveryEntry, SlotRecoveryEntry.id == SlotOffer.queue_entry_id).where(SlotRecoveryEntry.student_id == (me.id if me else -1))
    elif not is_office(user):
        raise HTTPException(403, "Offers are visible to the learner and the office")
    if open_only:
        q = q.where(SlotOffer.status == OfferStatus.OPEN)
    return [offer_out(db, o) for o in db.scalars(q.limit(200))]


def _own_offer(db: Session, user: User, offer_id: int) -> SlotOffer:
    o = get_or_404(db, SlotOffer, offer_id)
    e = db.get(SlotRecoveryEntry, o.queue_entry_id)
    ensure_student_access(db, user, e.student_id)
    if user.role_name == RoleName.INSTRUCTOR:
        raise HTTPException(403, "Not allowed")
    return o


@router.post("/offers/{offer_id}/accept")
def accept(offer_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    _own_offer(db, user, offer_id)
    o = svc.accept_offer(db, offer_id, user)
    db.commit()
    return offer_out(db, o)


@router.post("/offers/{offer_id}/decline")
def decline(offer_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    _own_offer(db, user, offer_id)
    o = svc.decline_offer(db, offer_id, user)
    db.commit()
    return offer_out(db, o)


# ------------------------------------------------------------------ instructor leave
class InstructorLeaveIn(BaseModel):
    start_date: date
    end_date: date
    reason: str = Field(min_length=3, max_length=200)
    details: str | None = Field(default=None, max_length=1000)
    instructor_id: int | None = Field(default=None, description="Office only: apply on an instructor's behalf")


@router.post("/instructor", status_code=201)
def request_instructor_leave(body: InstructorLeaveIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    if user.role_name == RoleName.INSTRUCTOR:
        i = require_instructor(db, user)
        if body.instructor_id not in (None, i.id):
            raise HTTPException(403, "You can apply for your own leave only")
    else:
        if body.instructor_id is None:
            raise HTTPException(422, "Choose the instructor")
        i = get_or_404(db, Instructor, body.instructor_id)
    r = svc.submit_instructor_leave(db, i, body.start_date, body.end_date, body.reason.strip(), body.details, user)
    db.commit()
    return ileave_out(db, r)


@router.get("/instructor")
def list_instructor_leave(status: LeaveStatus | None = None, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    q = select(InstructorLeaveRequest).order_by(InstructorLeaveRequest.start_date.desc(), InstructorLeaveRequest.id.desc())
    if user.role_name == RoleName.INSTRUCTOR:
        q = q.where(InstructorLeaveRequest.instructor_id == require_instructor(db, user).id)
    if status:
        q = q.where(InstructorLeaveRequest.status == status)
    return [ileave_out(db, r) for r in db.scalars(q.limit(200))]


@router.post("/instructor/{request_id}/decide")
def decide_instructor_leave(request_id: int, body: DecideIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    r = svc.decide_instructor_leave(db, get_or_404(db, InstructorLeaveRequest, request_id), body.approve, body.note, user)
    db.commit()
    return ileave_out(db, r)


@router.post("/instructor/{request_id}/withdraw")
def withdraw_instructor_leave(request_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    r = get_or_404(db, InstructorLeaveRequest, request_id)
    if user.role_name == RoleName.INSTRUCTOR and r.instructor_id != require_instructor(db, user).id:
        raise HTTPException(403, "Not your request")
    svc.cancel_instructor_leave(db, r, user)
    db.commit()
    return ileave_out(db, r)


@router.get("/substitutions/mine")
def my_substitutions(db: Session = Depends(get_db), user: User = Depends(require_roles(RoleName.INSTRUCTOR))):
    """Upcoming lessons reassigned to this instructor to cover a colleague."""
    me = require_instructor(db, user)
    rows = db.scalars(select(Lesson).where(Lesson.instructor_id == me.id, Lesson.allocation_source == AllocationSource.REALLOCATION,
                                           Lesson.status == LessonStatus.SCHEDULED, Lesson.start_at >= now_utc()).order_by(Lesson.start_at))
    return [LessonOut.of(l) for l in rows]


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    svc.expire_offers(db)
    db.commit()

    def c(model, *conds):
        return db.scalar(select(func.count()).select_from(model).where(*conds))

    return {"sick_pending": c(SickLeaveRequest, SickLeaveRequest.status == LeaveStatus.PENDING),
            "instructor_pending": c(InstructorLeaveRequest, InstructorLeaveRequest.status == LeaveStatus.PENDING),
            "queue_waiting": c(SlotRecoveryEntry, SlotRecoveryEntry.status == QueueStatus.WAITING),
            "queue_offered": c(SlotRecoveryEntry, SlotRecoveryEntry.status == QueueStatus.OFFERED),
            "offers_open": c(SlotOffer, SlotOffer.status == OfferStatus.OPEN),
            "recovered_total": c(SlotRecoveryEntry, SlotRecoveryEntry.status == QueueStatus.BOOKED)}
