"""Instructor substitution queue. Proposals are created by CP-SAT when an instructor's leave is approved, an
instructor is marked unavailable, a vehicle breaks down or fails inspection. Nothing changes until management applies one.
These routes are the substitution module's names for the same proposals as /scheduling/reallocations."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1 import scheduling
from app.core.database import get_db
from app.core.deps import OFFICE, require_roles
from app.models import User

router = APIRouter(prefix="/substitution", tags=["leave & recovery"])


@router.get("/proposals")
def proposals(db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    return scheduling.list_proposals(db, user)


@router.post("/proposals/{proposal_id}/apply")
def apply(proposal_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    return scheduling.apply_proposal(proposal_id, db, user)


@router.post("/proposals/{proposal_id}/discard")
def discard(proposal_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    return scheduling.discard_proposal(proposal_id, db, user)
