"""Sick leave, the slot recovery queue, replacement-slot offers and instructor leave.

Learner sick leave (two reporting methods, plus office entry):
  1 create request (portal, via instructor, or office)   2 validate the lesson (theirs, scheduled, in the future)
  3 apply the configured policy on approval (charged or returned to balance)
  4 release the slot to other queued learners             5 put the sick learner in the recovery queue (priority 1)
  6 offer released slots to eligible learners             7 first to accept books it (transaction + row locks
                                                            + the database exclusion constraints); others withdrawn
Queue order: priority (1 sick leave, 2 school-side missed lesson, 3 waiting list), then waiting time (oldest first).
Eligibility for a slot = every hard booking constraint passes for that learner (booking.validate_booking), the
learner has a lesson left, the slot length fits their course, and the hour matches their stated preference.

Instructor leave: request -> management approves -> CP-SAT substitution proposal for lessons in the leave window ->
management applies it -> learners and both instructors notified. Nothing is overwritten silently.
"""
import uuid
from datetime import date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import rules
from app.core.time import local_tz, now_utc, to_local, today_local
from app.models import (Enrollment, Instructor, InstructorLeaveRequest, Lesson, SickLeaveRequest, SlotOffer, SlotRecoveryEntry, Student,
                        User, Vehicle)
from app.models.enums import (AllocationSource, CancelCategory, EnrollmentStatus, LeaveStatus, LessonStatus, OfferStatus,
                              QUEUE_PRIORITY, QueueSource, QueueStatus, SickLeaveMethod)
from app.services import booking, reallocation
from app.services.audit import audit, notify
from app.services.messaging import send_sms

OPEN_ENTRY = (QueueStatus.WAITING, QueueStatus.OFFERED)
MIN_LEAD = timedelta(hours=1)  # a slot starting within the hour is not offered: nobody could get there


def tell_student(db: Session, student: Student, *, kind: str, title: str, body: str, entity_type: str, entity_id: int,
                 sms: bool = False) -> str | None:
    if student.user_id:
        notify(db, user_id=student.user_id, kind=kind, title=title, body=body, entity_type=entity_type, entity_id=entity_id)
    return send_sms(student.phone, f"FirstGear: {title}. {body}") if sms else None


def tell_office(db: Session, *, kind: str, title: str, body: str, entity_type: str, entity_id: int) -> None:
    for role in ("ADMIN", "STAFF"):
        notify(db, role=role, kind=kind, title=title, body=body, entity_type=entity_type, entity_id=entity_id)


# ------------------------------------------------------------------ queue
def enqueue(db: Session, enrollment: Enrollment, source: QueueSource, actor_id: int | None, *, sick_leave_id: int | None = None,
            missed_lesson_id: int | None = None, preferred_hours: list[int] | None = None, note: str | None = None) -> SlotRecoveryEntry:
    """One open entry per enrollment. A higher-priority reason upgrades an existing entry instead of duplicating it."""
    if enrollment.status != EnrollmentStatus.ACTIVE:
        raise HTTPException(409, "Enrollment is not active")
    prio = QUEUE_PRIORITY[source]
    e = db.scalar(select(SlotRecoveryEntry).where(SlotRecoveryEntry.enrollment_id == enrollment.id,
                                                  SlotRecoveryEntry.status.in_(OPEN_ENTRY)))
    if e is not None:
        if prio < e.priority:
            e.priority, e.source = prio, source
            e.sick_leave_id = sick_leave_id or e.sick_leave_id
            e.missed_lesson_id = missed_lesson_id or e.missed_lesson_id
        if preferred_hours is not None:
            e.preferred_hours = preferred_hours
        audit(db, actor_id, "queue.updated", "slot_recovery_entry", e.id, priority=e.priority)
        return e
    e = SlotRecoveryEntry(student_id=enrollment.student_id, enrollment_id=enrollment.id, source=source, priority=prio,
                          sick_leave_id=sick_leave_id, missed_lesson_id=missed_lesson_id, preferred_hours=preferred_hours,
                          created_by=actor_id, note=note)
    db.add(e)
    db.flush()
    audit(db, actor_id, "queue.joined", "slot_recovery_entry", e.id, source=source.value, priority=prio)
    return e


def queue_order(db: Session):
    return (select(SlotRecoveryEntry).where(SlotRecoveryEntry.status.in_(OPEN_ENTRY))
            .order_by(SlotRecoveryEntry.priority, SlotRecoveryEntry.created_at, SlotRecoveryEntry.id))


def _has_open_offer(db: Session, entry_id: int) -> bool:
    return db.scalar(select(SlotOffer.id).where(SlotOffer.queue_entry_id == entry_id, SlotOffer.status == OfferStatus.OPEN).limit(1)) is not None


def eligibility(db: Session, entry: SlotRecoveryEntry, start: datetime, end: datetime, instructor: Instructor, vehicle: Vehicle) -> list[str]:
    enr = db.get(Enrollment, entry.enrollment_id)
    if enr is None or enr.status != EnrollmentStatus.ACTIVE:
        return ["Enrollment not active"]
    if start + timedelta(minutes=enr.course.lesson_minutes) > end:
        return ["Slot shorter than this course's lesson"]
    if entry.preferred_hours and to_local(start).hour not in entry.preferred_hours:
        return ["Outside the learner's preferred hours"]
    if booking.lesson_countdown(db, enr).remaining <= 0:
        return ["No lessons remaining"]
    _, errs = booking.validate_booking(db, enr, instructor, vehicle, start)
    return errs


def release_slot(db: Session, *, start: datetime, end: datetime, instructor_id: int, vehicle_id: int,
                 released_from_lesson_id: int | None, exclude_student_ids: set[int] = frozenset(),
                 slot_group: str | None = None) -> list[SlotOffer]:
    """Offer a freed slot to the best-placed eligible learners in the queue. Nothing is booked yet."""
    now = now_utc()
    if start - now < MIN_LEAD:
        return []
    instructor, vehicle = db.get(Instructor, instructor_id), db.get(Vehicle, vehicle_id)
    if instructor is None or vehicle is None:
        return []
    group = slot_group or str(uuid.uuid4())
    expires = min(now + timedelta(hours=rules.get("offer_expiry_hours")), start - MIN_LEAD)
    offers: list[SlotOffer] = []
    for entry in db.scalars(queue_order(db)):
        if len(offers) >= rules.get("offer_candidates"):
            break
        if entry.student_id in exclude_student_ids or _has_open_offer(db, entry.id):
            continue
        if eligibility(db, entry, start, end, instructor, vehicle):
            continue
        enr = db.get(Enrollment, entry.enrollment_id)
        o = SlotOffer(slot_group=group, queue_entry_id=entry.id, start_at=start,
                      end_at=start + timedelta(minutes=enr.course.lesson_minutes), instructor_id=instructor_id, vehicle_id=vehicle_id,
                      released_from_lesson_id=released_from_lesson_id, expires_at=expires)
        db.add(o)
        db.flush()
        entry.status = QueueStatus.OFFERED
        st = db.get(Student, entry.student_id)
        o.sms_status = tell_student(db, st, kind="SLOT_OFFER", title="Replacement slot available",
                                    body=f"{to_local(start):%a %d %b %H:%M} with {instructor.full_name}. Accept before {to_local(expires):%d %b %H:%M}.",
                                    entity_type="slot_offer", entity_id=o.id, sms=True)
        audit(db, None, "offer.created", "slot_offer", o.id, entry=entry.id, priority=entry.priority, group=group)
        offers.append(o)
    return offers


def _reoffer_group(db: Session, group: str) -> None:
    """After a decline or expiry, offer the slot to the next learners if nobody holds or took it."""
    offers = list(db.scalars(select(SlotOffer).where(SlotOffer.slot_group == group)))
    if not offers or any(o.status in (OfferStatus.OPEN, OfferStatus.ACCEPTED) for o in offers):
        return
    o0 = offers[0]
    tried = {db.get(SlotRecoveryEntry, o.queue_entry_id).student_id for o in offers}
    release_slot(db, start=o0.start_at, end=max(o.end_at for o in offers), instructor_id=o0.instructor_id, vehicle_id=o0.vehicle_id,
                 released_from_lesson_id=o0.released_from_lesson_id, exclude_student_ids=tried, slot_group=group)


def _entry_back_to_waiting(db: Session, entry: SlotRecoveryEntry) -> None:
    if entry.status == QueueStatus.OFFERED and not _has_open_offer(db, entry.id):
        entry.status = QueueStatus.WAITING


def expire_offers(db: Session) -> int:
    """Lazy expiry, run at the start of every queue/offer endpoint (no background worker needed offline)."""
    now = now_utc()
    stale = list(db.scalars(select(SlotOffer).where(SlotOffer.status == OfferStatus.OPEN,
                                                    or_(SlotOffer.expires_at <= now, SlotOffer.start_at <= now + MIN_LEAD))))
    groups = set()
    for o in stale:
        o.status, o.responded_at = OfferStatus.EXPIRED, now
        groups.add(o.slot_group)
    db.flush()
    for o in stale:
        _entry_back_to_waiting(db, db.get(SlotRecoveryEntry, o.queue_entry_id))
    for g in groups:
        _reoffer_group(db, g)
    return len(stale)


def _create_lesson(db: Session, enr: Enrollment, instructor: Instructor, vehicle: Vehicle, start: datetime, actor_id: int | None,
                   source: AllocationSource) -> Lesson:
    _, errs = booking.validate_booking(db, enr, instructor, vehicle, start)
    if booking.lesson_countdown(db, enr).remaining <= 0:
        errs.append("No lessons remaining on this course")
    if errs:
        raise HTTPException(409, {"message": "This slot can no longer be booked", "violations": errs})
    st = enr.student
    l = Lesson(enrollment_id=enr.id, student_id=enr.student_id, instructor_id=instructor.id, vehicle_id=vehicle.id, start_at=start,
               end_at=start + timedelta(minutes=enr.course.lesson_minutes), allocation_source=source, created_by=actor_id,
               pickup_lat=st.pickup_lat if st.needs_pickup else None, pickup_lng=st.pickup_lng if st.needs_pickup else None)
    try:
        with db.begin_nested():
            db.add(l)
            db.flush()
    except IntegrityError:
        raise HTTPException(409, "Booking conflict: the instructor, vehicle or learner is already booked at that time")
    if instructor.user_id:
        notify(db, user_id=instructor.user_id, kind="LESSON_BOOKED", title="Replacement lesson booked",
               body=f"{st.full_name} at {to_local(start):%d %b %H:%M} in {vehicle.code}", entity_type="lesson", entity_id=l.id)
    return l


def accept_offer(db: Session, offer_id: int, actor: User) -> SlotOffer:
    """First learner to accept books the slot. Row locks on the whole offer group serialise concurrent accepts;
    the lesson exclusion constraints are the final guard."""
    expire_offers(db)
    o = db.scalar(select(SlotOffer).where(SlotOffer.id == offer_id).with_for_update())
    if o is None:
        raise HTTPException(404, "Offer not found")
    group = list(db.scalars(select(SlotOffer).where(SlotOffer.slot_group == o.slot_group).order_by(SlotOffer.id).with_for_update()))
    if any(g.status == OfferStatus.ACCEPTED for g in group):
        raise HTTPException(409, "Sorry, another learner has already taken this slot")
    if o.status != OfferStatus.OPEN:
        raise HTTPException(409, f"This offer is {o.status.value.lower()}")
    entry = db.get(SlotRecoveryEntry, o.queue_entry_id)
    enr = db.get(Enrollment, entry.enrollment_id)
    try:
        lesson = _create_lesson(db, enr, db.get(Instructor, o.instructor_id), db.get(Vehicle, o.vehicle_id), o.start_at, actor.id,
                                AllocationSource.RECOVERY)
    except HTTPException:
        o.status, o.responded_at = OfferStatus.EXPIRED, now_utc()
        _entry_back_to_waiting(db, entry)
        db.commit()
        raise
    now = now_utc()
    o.status, o.responded_at, o.lesson_id = OfferStatus.ACCEPTED, now, lesson.id
    entry.status, entry.booked_lesson_id, entry.booked_at = QueueStatus.BOOKED, lesson.id, now
    for g in group:
        if g.id != o.id and g.status == OfferStatus.OPEN:
            g.status, g.responded_at = OfferStatus.WITHDRAWN, now
    db.flush()
    for g in group:
        if g.id != o.id:
            other = db.get(SlotRecoveryEntry, g.queue_entry_id)
            _entry_back_to_waiting(db, other)
    # the learner is booked now: their other open offers go back to the queue
    freed = []
    for other_offer in db.scalars(select(SlotOffer).where(SlotOffer.queue_entry_id == entry.id, SlotOffer.status == OfferStatus.OPEN)):
        other_offer.status, other_offer.responded_at = OfferStatus.WITHDRAWN, now
        freed.append(other_offer.slot_group)
    db.flush()
    for g in freed:
        _reoffer_group(db, g)
    audit(db, actor.id, "offer.accepted", "slot_offer", o.id, lesson_id=lesson.id, entry=entry.id)
    return o


def decline_offer(db: Session, offer_id: int, actor: User) -> SlotOffer:
    expire_offers(db)
    o = db.scalar(select(SlotOffer).where(SlotOffer.id == offer_id).with_for_update())
    if o is None:
        raise HTTPException(404, "Offer not found")
    if o.status != OfferStatus.OPEN:
        raise HTTPException(409, f"This offer is {o.status.value.lower()}")
    o.status, o.responded_at = OfferStatus.DECLINED, now_utc()
    db.flush()
    _entry_back_to_waiting(db, db.get(SlotRecoveryEntry, o.queue_entry_id))
    audit(db, actor.id, "offer.declined", "slot_offer", o.id)
    _reoffer_group(db, o.slot_group)
    return o


def book_from_queue(db: Session, entry: SlotRecoveryEntry, start: datetime, instructor_id: int, vehicle_id: int, actor: User) -> Lesson:
    """The learner (or office) picks any currently free slot for a queued entry."""
    if entry.status not in OPEN_ENTRY:
        raise HTTPException(409, f"Queue entry is {entry.status.value.lower()}")
    enr = db.get(Enrollment, entry.enrollment_id)
    lesson = _create_lesson(db, enr, db.get(Instructor, instructor_id) or _404("Instructor"), db.get(Vehicle, vehicle_id) or _404("Vehicle"),
                            start, actor.id, AllocationSource.RECOVERY)
    now = now_utc()
    entry.status, entry.booked_lesson_id, entry.booked_at = QueueStatus.BOOKED, lesson.id, now
    for o in db.scalars(select(SlotOffer).where(SlotOffer.queue_entry_id == entry.id, SlotOffer.status == OfferStatus.OPEN)):
        o.status, o.responded_at = OfferStatus.WITHDRAWN, now
    audit(db, actor.id, "queue.booked", "slot_recovery_entry", entry.id, lesson_id=lesson.id)
    return lesson


def _404(label: str):
    raise HTTPException(404, f"{label} not found")


def cancel_entry(db: Session, entry: SlotRecoveryEntry, actor: User) -> None:
    if entry.status not in OPEN_ENTRY:
        raise HTTPException(409, f"Queue entry is {entry.status.value.lower()}")
    entry.status = QueueStatus.CANCELLED
    now = now_utc()
    groups = []
    for o in db.scalars(select(SlotOffer).where(SlotOffer.queue_entry_id == entry.id, SlotOffer.status == OfferStatus.OPEN)):
        o.status, o.responded_at = OfferStatus.WITHDRAWN, now
        groups.append(o.slot_group)
    db.flush()
    for g in groups:
        _reoffer_group(db, g)
    audit(db, actor.id, "queue.cancelled", "slot_recovery_entry", entry.id)


# ------------------------------------------------------------------ learner sick leave
def submit_sick_leave(db: Session, lesson: Lesson, method: SickLeaveMethod, reason: str, details: str | None, actor: User) -> SickLeaveRequest:
    if lesson.status != LessonStatus.SCHEDULED:
        raise HTTPException(409, f"Lesson is {lesson.status.value.lower()}; sick leave applies to scheduled lessons only")
    if lesson.start_at <= now_utc():
        raise HTTPException(409, "This lesson has already started. Ask the instructor to mark attendance instead")
    if db.scalar(select(SickLeaveRequest.id).where(SickLeaveRequest.lesson_id == lesson.id,
                                                   SickLeaveRequest.status.in_([LeaveStatus.PENDING, LeaveStatus.APPROVED]))):
        raise HTTPException(409, "Sick leave has already been reported for this lesson")
    r = SickLeaveRequest(student_id=lesson.student_id, lesson_id=lesson.id, method=method, reported_by=actor.id, reason=reason, details=details)
    db.add(r)
    db.flush()
    audit(db, actor.id, "sick_leave.submitted", "sick_leave", r.id, method=method.value, lesson_id=lesson.id)  # no medical detail in the log
    when = f"{to_local(lesson.start_at):%a %d %b %H:%M}"
    tell_office(db, kind="SICK_LEAVE_SUBMITTED", title="Sick leave to review",
                body=f"{lesson.student.full_name}, lesson {when}", entity_type="sick_leave", entity_id=r.id)
    if method != SickLeaveMethod.VIA_INSTRUCTOR and lesson.instructor.user_id:
        notify(db, user_id=lesson.instructor.user_id, kind="SICK_LEAVE_SUBMITTED", title="Learner reported sick",
               body=f"{lesson.student.full_name}, lesson {when} (awaiting approval)", entity_type="lesson", entity_id=lesson.id)
    if method == SickLeaveMethod.VIA_INSTRUCTOR:
        tell_student(db, lesson.student, kind="SICK_LEAVE_SUBMITTED", title="Sick leave reported for you",
                     body=f"Your instructor reported your absence for {when}. The office will confirm.", entity_type="sick_leave", entity_id=r.id)
    if not rules.get("sick_leave_requires_approval"):
        decide_sick_leave(db, r, True, "Approved automatically (school policy)", None)
    return r


def decide_sick_leave(db: Session, r: SickLeaveRequest, approve: bool, note: str | None, actor: User | None) -> SickLeaveRequest:
    if r.status != LeaveStatus.PENDING:
        raise HTTPException(409, f"Request is already {r.status.value.lower()}")
    lesson = db.get(Lesson, r.lesson_id)
    actor_id = actor.id if actor else None
    r.decided_by, r.decided_at, r.decision_note = actor_id, now_utc(), note
    when = f"{to_local(lesson.start_at):%a %d %b %H:%M}"
    if not approve:
        r.status = LeaveStatus.REJECTED
        audit(db, actor_id, "sick_leave.rejected", "sick_leave", r.id)
        tell_student(db, lesson.student, kind="SICK_LEAVE_REJECTED", title="Sick leave not approved",
                     body=f"Lesson {when} stays booked. {note or ''}".strip(), entity_type="sick_leave", entity_id=r.id)
        return r
    if lesson.status != LessonStatus.SCHEDULED or lesson.start_at <= now_utc():
        raise HTTPException(409, "The lesson is no longer upcoming; record attendance for it instead")
    charged = bool(rules.get("sick_leave_counts_as_used"))
    r.status, r.charged = LeaveStatus.APPROVED, charged
    lesson.status = LessonStatus.LATE_CANCELLED if charged else LessonStatus.CANCELLED
    lesson.cancelled_at, lesson.cancel_reason, lesson.cancel_category = now_utc(), f"Sick leave #{r.id}", CancelCategory.SICK_LEAVE.value
    db.flush()
    enr = db.get(Enrollment, lesson.enrollment_id)
    queued = None
    if booking.lesson_countdown(db, enr).remaining > 0 and enr.status == EnrollmentStatus.ACTIVE:
        queued = enqueue(db, enr, QueueSource.SICK_LEAVE, actor_id, sick_leave_id=r.id, missed_lesson_id=lesson.id)
    audit(db, actor_id, "sick_leave.approved", "sick_leave", r.id, charged=charged, queued=bool(queued))
    tell_student(db, lesson.student, kind="SICK_LEAVE_APPROVED", title="Sick leave approved",
                 body=(f"Lesson {when} cancelled" + (" and counted as used (school policy)." if charged else " and returned to your balance.")
                       + (" You are first in line for replacement slots." if queued else "")),
                 entity_type="sick_leave", entity_id=r.id)
    if lesson.instructor.user_id:
        notify(db, user_id=lesson.instructor.user_id, kind="LESSON_CANCELLED", title="Lesson cancelled: sick leave",
               body=f"{lesson.student.full_name} {when}. The slot is being offered to waiting learners.", entity_type="lesson", entity_id=lesson.id)
    release_slot(db, start=lesson.start_at, end=lesson.end_at, instructor_id=lesson.instructor_id, vehicle_id=lesson.vehicle_id,
                 released_from_lesson_id=lesson.id, exclude_student_ids={lesson.student_id})
    return r


def cancel_sick_leave(db: Session, r: SickLeaveRequest, actor: User) -> None:
    if r.status != LeaveStatus.PENDING:
        raise HTTPException(409, "Only a pending request can be withdrawn")
    r.status = LeaveStatus.CANCELLED
    audit(db, actor.id, "sick_leave.withdrawn", "sick_leave", r.id)


# ------------------------------------------------------------------ instructor leave
def window_of(start: date, end: date) -> tuple[datetime, datetime]:
    tz = local_tz()
    return datetime.combine(start, datetime.min.time(), tz), datetime.combine(end + timedelta(days=1), datetime.min.time(), tz)


def submit_instructor_leave(db: Session, instructor: Instructor, start: date, end: date, reason: str, details: str | None,
                            actor: User) -> InstructorLeaveRequest:
    if end < start:
        raise HTTPException(422, "End date must be on or after the start date")
    if start < today_local():
        raise HTTPException(422, "Leave cannot start in the past")
    if (end - start).days > 60:
        raise HTTPException(422, "A single leave request can cover at most 60 days")
    clash = db.scalar(select(InstructorLeaveRequest).where(
        InstructorLeaveRequest.instructor_id == instructor.id, InstructorLeaveRequest.status.in_([LeaveStatus.PENDING, LeaveStatus.APPROVED]),
        InstructorLeaveRequest.start_date <= end, InstructorLeaveRequest.end_date >= start))
    if clash:
        raise HTTPException(409, f"Overlaps leave request #{clash.id} ({clash.start_date} to {clash.end_date})")
    r = InstructorLeaveRequest(instructor_id=instructor.id, start_date=start, end_date=end, reason=reason, details=details, requested_by=actor.id)
    db.add(r)
    db.flush()
    n = len(reallocation.affected_lessons(db, instructor_id=instructor.id, window=window_of(start, end)))
    audit(db, actor.id, "instructor_leave.submitted", "instructor_leave", r.id, start=str(start), end=str(end))
    tell_office(db, kind="INSTRUCTOR_LEAVE_SUBMITTED", title="Instructor leave to review",
                body=f"{instructor.full_name}: {start:%d %b} to {end:%d %b}, {n} lesson(s) affected", entity_type="instructor_leave", entity_id=r.id)
    return r


def decide_instructor_leave(db: Session, r: InstructorLeaveRequest, approve: bool, note: str | None, actor: User) -> InstructorLeaveRequest:
    if r.status != LeaveStatus.PENDING:
        raise HTTPException(409, f"Request is already {r.status.value.lower()}")
    i = db.get(Instructor, r.instructor_id)
    r.decided_by, r.decided_at, r.decision_note = actor.id, now_utc(), note
    if not approve:
        r.status = LeaveStatus.REJECTED
        audit(db, actor.id, "instructor_leave.rejected", "instructor_leave", r.id)
        if i.user_id:
            notify(db, user_id=i.user_id, kind="LEAVE_REJECTED", title="Leave not approved",
                   body=f"{r.start_date:%d %b} to {r.end_date:%d %b}. {note or ''}".strip(), entity_type="instructor_leave", entity_id=r.id)
        return r
    r.status = LeaveStatus.APPROVED
    db.flush()  # the approved leave is now a hard constraint for the substitution search
    p = reallocation.propose(db, trigger=f"{i.full_name} on leave {r.start_date:%d %b}-{r.end_date:%d %b}: {r.reason}",
                             actor_id=actor.id, instructor_id=i.id, window=window_of(r.start_date, r.end_date))
    r.proposal_id = p.id
    audit(db, actor.id, "instructor_leave.approved", "instructor_leave", r.id, proposal=p.id, affected=len(p.changes) + len(p.unresolved))
    if i.user_id:
        notify(db, user_id=i.user_id, kind="LEAVE_APPROVED", title="Leave approved",
               body=f"{r.start_date:%d %b} to {r.end_date:%d %b}. Your lessons in that period are being reassigned.",
               entity_type="instructor_leave", entity_id=r.id)
    return r


def cancel_instructor_leave(db: Session, r: InstructorLeaveRequest, actor: User) -> None:
    if r.status != LeaveStatus.PENDING:
        raise HTTPException(409, "Only a pending request can be withdrawn")
    r.status = LeaveStatus.CANCELLED
    audit(db, actor.id, "instructor_leave.withdrawn", "instructor_leave", r.id)
