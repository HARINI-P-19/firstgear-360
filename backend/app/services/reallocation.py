"""Disruption handling (vehicle breakdown / instructor unavailable).

1 mark resource unavailable (caller)   4 check instructor availability (inside optimizer hard constraints)
2 find affected future bookings        5 recompute allocations with CP-SAT (same time preferred, +-2h window,
3 find alternative vehicles               same instructor preferred)
6 store a PROPOSAL (nothing changes yet)  7 a staff member confirms  8 bookings updated  9 notifications sent
"""
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import now_utc, to_local
from app.models import Enrollment, Instructor, Lesson, ReallocationProposal, Student, Vehicle
from app.models.enums import AllocationSource, LessonStatus, ReallocationStatus
from app.services import booking
from app.services.audit import audit, notify
from app.services.scheduler import Request, optimize


def affected_lessons(db: Session, *, vehicle_id: int | None = None, instructor_id: int | None = None,
                     window: tuple[datetime, datetime] | None = None) -> list[Lesson]:
    q = select(Lesson).where(Lesson.status == LessonStatus.SCHEDULED, Lesson.end_at > now_utc())
    if window:
        q = q.where(Lesson.start_at >= window[0], Lesson.start_at < window[1])
    if vehicle_id:
        q = q.where(Lesson.vehicle_id == vehicle_id)
    if instructor_id:
        q = q.where(Lesson.instructor_id == instructor_id)
    return list(db.scalars(q.order_by(Lesson.start_at)))


def propose(db: Session, *, trigger: str, actor_id: int | None, vehicle_id: int | None = None,
            instructor_id: int | None = None, window: tuple[datetime, datetime] | None = None) -> ReallocationProposal:
    """Substitute ranking happens inside CP-SAT: qualification, shift, leave and existing bookings are hard
    constraints; same time slot, the learner's preferred instructor and balanced workload are preferred."""
    lessons = affected_lessons(db, vehicle_id=vehicle_id, instructor_id=instructor_id, window=window)
    changes, unresolved = [], []
    if lessons:
        reqs = [Request(enrollment_id=l.enrollment_id, preferred_start=l.start_at, window_minutes=120,
                        preferred_instructor_id=l.instructor_id if l.instructor_id != instructor_id else None,
                        pickup=(l.pickup_lat, l.pickup_lng) if l.pickup_lat is not None else None, lesson_id=l.id) for l in lessons]
        res = optimize(db, reqs, exclude_lesson_ids=tuple(l.id for l in lessons),
                       excluded_vehicle_ids={vehicle_id} if vehicle_id else set(),
                       excluded_instructor_ids={instructor_id} if instructor_id else set())
        by_id = {l.id: l for l in lessons}
        for a in res.assignments:
            l = by_id[a.lesson_id]
            changes.append({"lesson_id": l.id, "student_name": l.student.full_name,
                            "from": {"start_at": to_local(l.start_at).isoformat(), "instructor_id": l.instructor_id,
                                     "instructor_name": l.instructor.full_name, "vehicle_id": l.vehicle_id, "vehicle_code": l.vehicle.code},
                            "to": {"start_at": a.start_at.isoformat(), "end_at": a.end_at.isoformat(), "instructor_id": a.instructor_id,
                                   "instructor_name": a.instructor_name, "vehicle_id": a.vehicle_id, "vehicle_code": a.vehicle_code},
                            "time_shift_minutes": int((a.start_at - l.start_at).total_seconds() // 60)})
        for u in res.unassigned:
            l = by_id[u["lesson_id"]]
            unresolved.append({"lesson_id": l.id, "student_name": l.student.full_name, "start_at": to_local(l.start_at).isoformat(),
                               "reasons": u["reasons"]})
    p = ReallocationProposal(trigger=trigger, vehicle_id=vehicle_id, instructor_id=instructor_id, changes=changes,
                             unresolved=unresolved, created_by=actor_id)
    db.add(p)
    db.flush()
    audit(db, actor_id, "reallocation.proposed", "reallocation", p.id, affected=len(lessons), resolved=len(changes))
    if lessons:
        notify(db, role="ADMIN", kind="REALLOCATION_PROPOSED", title=f"{len(lessons)} lesson(s) affected",
               body=f"{trigger}. Review proposal #{p.id}.", entity_type="reallocation", entity_id=p.id)
    return p


def apply(db: Session, p: ReallocationProposal, actor_id: int) -> ReallocationProposal:
    if p.status != ReallocationStatus.PROPOSED:
        raise HTTPException(409, f"Proposal is already {p.status.value}")
    problems = []
    moving = tuple(c["lesson_id"] for c in p.changes)
    for c in p.changes:
        l = db.get(Lesson, c["lesson_id"])
        if l is None or l.status != LessonStatus.SCHEDULED:
            problems.append(f"Lesson {c['lesson_id']} is no longer scheduled")
            continue
        start = datetime.fromisoformat(c["to"]["start_at"])
        _, errs = booking.validate_booking(db, db.get(Enrollment, l.enrollment_id), db.get(Instructor, c["to"]["instructor_id"]),
                                           db.get(Vehicle, c["to"]["vehicle_id"]), start, exclude_ids=moving)
        if errs:
            problems.append(f"Lesson {l.id}: {errs[0]}")
            continue
        l.instructor_id, l.vehicle_id = c["to"]["instructor_id"], c["to"]["vehicle_id"]
        l.start_at, l.end_at = start, datetime.fromisoformat(c["to"]["end_at"])
        l.allocation_source = AllocationSource.REALLOCATION
        stu = db.get(Student, l.student_id)
        if stu.user_id:
            notify(db, user_id=stu.user_id, kind="LESSON_CHANGED", title="Your lesson was rescheduled",
                   body=f"New time {to_local(start):%d %b %H:%M} with {c['to']['instructor_name']} in {c['to']['vehicle_code']}",
                   entity_type="lesson", entity_id=l.id)
        new_i, old_i = db.get(Instructor, c["to"]["instructor_id"]), db.get(Instructor, c["from"]["instructor_id"])
        if new_i and new_i.user_id and new_i.id != (old_i.id if old_i else None):
            notify(db, user_id=new_i.user_id, kind="SUBSTITUTION_ASSIGNED", title="Substitution assigned to you",
                   body=f"{c['student_name']} at {to_local(start):%d %b %H:%M} in {c['to']['vehicle_code']} (covering {c['from']['instructor_name']})",
                   entity_type="lesson", entity_id=l.id)
        if old_i and old_i.user_id and new_i and new_i.id == old_i.id:
            notify(db, user_id=old_i.user_id, kind="LESSON_CHANGED", title="Lesson changed",
                   body=f"{c['student_name']}: now {to_local(start):%d %b %H:%M} in {c['to']['vehicle_code']}", entity_type="lesson", entity_id=l.id)
        elif old_i and old_i.user_id:
            notify(db, user_id=old_i.user_id, kind="LESSON_REASSIGNED", title="Lesson reassigned",
                   body=f"{c['student_name']} {c['from']['start_at'][:16].replace('T', ' ')} now with {c['to']['instructor_name']}",
                   entity_type="lesson", entity_id=l.id)
        audit(db, actor_id, "lesson.reallocated", "lesson", l.id, proposal=p.id, frm=c["from"], to=c["to"])
    if problems:
        db.rollback()
        raise HTTPException(409, {"message": "Proposal is stale, create a new one", "problems": problems})
    db.flush()  # the DB exclusion constraints are the final guard against overlaps
    for u in p.unresolved:
        notify(db, role="STAFF", kind="LESSON_NEEDS_ATTENTION", title=f"Contact {u['student_name']}",
               body=f"No alternative found for lesson #{u['lesson_id']}: {'; '.join(u['reasons'][:2])}", entity_type="lesson", entity_id=u["lesson_id"])
    p.status, p.decided_by, p.decided_at = ReallocationStatus.APPLIED, actor_id, now_utc()
    audit(db, actor_id, "reallocation.applied", "reallocation", p.id)
    return p
