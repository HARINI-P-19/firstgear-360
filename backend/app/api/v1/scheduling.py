from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ADMIN, ANY, OFFICE, ensure_student_access, get_or_404, require_roles
from app.core.time import local_tz
from app.models import Enrollment, Instructor, ReallocationProposal, User
from app.models.enums import AllocationSource, ReallocationStatus
from app.api.v1.lessons import LessonIn, book
from app.schemas.common import LessonOut
from app.services import reallocation, scheduler
from app.services.audit import audit

router = APIRouter(prefix="/scheduling", tags=["scheduling"])


class OptimizeRequestIn(BaseModel):
    enrollment_id: int
    preferred_start: datetime
    window_minutes: int = Field(120, ge=0, le=840)
    preferred_instructor_id: int | None = None
    available_hours: list[int] | None = Field(default=None, max_length=24, description="Start hours the learner can make")

    @field_validator("preferred_start")
    @classmethod
    def aware(cls, v: datetime) -> datetime:
        return v if v.tzinfo else v.replace(tzinfo=local_tz())


class OptimizeIn(BaseModel):
    requests: list[OptimizeRequestIn] = Field(min_length=1, max_length=60)
    time_limit_s: float = Field(5, ge=1, le=30)


@router.post("/optimize")
def optimize(body: OptimizeIn, db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    """Proposes an allocation. Nothing is booked until /scheduling/apply is called."""
    ids = [r.enrollment_id for r in body.requests]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "Each enrollment may appear once per optimisation run")
    reqs = [scheduler.Request(**r.model_dump()) for r in body.requests]
    res = scheduler.optimize(db, reqs, time_limit_s=body.time_limit_s)
    return {"status": res.status, "objective": res.objective, "weights": res.weights, "stats": res.stats,
            "assignments": [a.__dict__ for a in res.assignments], "unassigned": res.unassigned,
            "formula": "C = w1*unassigned + w2*delay_min + w3*max_instructor_load + w4*travel_km + w5*preference_violations"}


class ApplyItem(BaseModel):
    enrollment_id: int
    instructor_id: int
    vehicle_id: int
    start_at: datetime


class ApplyIn(BaseModel):
    assignments: list[ApplyItem] = Field(min_length=1, max_length=60)


@router.post("/apply", response_model=list[LessonOut], status_code=201)
def apply(body: ApplyIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    """Books an optimizer proposal atomically: every lesson is re-validated; any failure rolls back all."""
    lessons = []
    for a in body.assignments:
        lessons.append(book(db, LessonIn(**a.model_dump()), user, AllocationSource.OPTIMIZER))
    db.commit()
    for l in lessons:
        db.refresh(l)
    return [LessonOut.of(l) for l in lessons]


@router.get("/available-slots")
def available_slots(enrollment_id: int, day: date, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    e = get_or_404(db, Enrollment, enrollment_id)
    ensure_student_access(db, user, e.student_id)
    return {"enrollment_id": e.id, "day": day, "lesson_minutes": e.course.lesson_minutes,
            "slots": scheduler.available_slots(db, e, day)}


class UnavailableIn(BaseModel):
    available: bool
    reason: str | None = Field(default=None, max_length=200)


@router.post("/instructors/{instructor_id}/availability")
def set_instructor_availability(instructor_id: int, body: UnavailableIn, db: Session = Depends(get_db),
                                user: User = Depends(require_roles(*OFFICE))):
    i = get_or_404(db, Instructor, instructor_id)
    if not body.available and not body.reason:
        raise HTTPException(422, "Give a reason when marking an instructor unavailable")
    i.is_available, i.unavailable_reason = body.available, None if body.available else body.reason
    audit(db, user.id, "instructor.availability", "instructor", i.id, available=body.available, reason=body.reason)
    proposal = None
    if not body.available:
        proposal = reallocation.propose(db, trigger=f"Instructor {i.full_name} unavailable: {body.reason}", actor_id=user.id,
                                        instructor_id=i.id)
    db.commit()
    return {"instructor_id": i.id, "is_available": i.is_available, "proposal": proposal_out(proposal) if proposal else None}


def proposal_out(p: ReallocationProposal) -> dict:
    return {"id": p.id, "trigger": p.trigger, "status": p.status.value, "vehicle_id": p.vehicle_id, "instructor_id": p.instructor_id,
            "changes": p.changes, "unresolved": p.unresolved, "created_at": p.created_at, "decided_at": p.decided_at}


@router.get("/reallocations")
def list_proposals(db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    return [proposal_out(p) for p in db.scalars(select(ReallocationProposal).order_by(ReallocationProposal.id.desc()).limit(50))]


@router.post("/reallocations/{proposal_id}/apply")
def apply_proposal(proposal_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    p = reallocation.apply(db, get_or_404(db, ReallocationProposal, proposal_id), user.id)
    db.commit()
    return proposal_out(p)


@router.post("/reallocations/{proposal_id}/discard")
def discard_proposal(proposal_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    p = get_or_404(db, ReallocationProposal, proposal_id)
    if p.status != ReallocationStatus.PROPOSED:
        raise HTTPException(409, f"Proposal is already {p.status.value}")
    p.status, p.decided_by = ReallocationStatus.DISCARDED, user.id
    audit(db, user.id, "reallocation.discarded", "reallocation", p.id)
    db.commit()
    return proposal_out(p)
