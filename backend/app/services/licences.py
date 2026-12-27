"""Licence registry. licence_records is the history; the enrollment's licence columns mirror the latest values
so existing screens and the deadline tracker keep working. All writes go through this module."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Enrollment, LicenceRecord
from app.models.enums import LicenceType


def _upsert(db: Session, e: Enrollment, kind: LicenceType, number: str, issued, expires, actor_id: int | None) -> None:
    r = db.scalar(select(LicenceRecord).where(LicenceRecord.enrollment_id == e.id, LicenceRecord.licence_type == kind))
    if r is None:
        r = LicenceRecord(student_id=e.student_id, enrollment_id=e.id, licence_type=kind, licence_no=number, recorded_by=actor_id)
        db.add(r)
    r.licence_no, r.issued_on, r.expires_on, r.recorded_by = number, issued, expires, actor_id
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        raise HTTPException(409, f"{kind.value.title()} licence number {number} is already recorded for another learner")


def sync_from_enrollment(db: Session, e: Enrollment, actor_id: int | None) -> None:
    if e.learner_licence_no:
        _upsert(db, e, LicenceType.LEARNER, e.learner_licence_no, e.learner_licence_issued_on, e.learner_licence_expires_on, actor_id)
    if e.driving_licence_no:
        _upsert(db, e, LicenceType.DRIVING, e.driving_licence_no, None, None, actor_id)


def records_for(db: Session, student_id: int) -> list[dict]:
    rows = db.scalars(select(LicenceRecord).where(LicenceRecord.student_id == student_id).order_by(LicenceRecord.id.desc()))
    return [{"id": r.id, "licence_type": r.licence_type.value, "licence_no": r.licence_no, "issued_on": r.issued_on,
             "expires_on": r.expires_on, "issuing_rto": r.issuing_rto, "enrollment_id": r.enrollment_id} for r in rows]
