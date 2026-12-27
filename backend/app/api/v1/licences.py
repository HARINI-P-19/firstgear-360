"""Licence registry, driving-test bookings and required-document checks (management)."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import rules
from app.core.database import get_db
from app.core.deps import ANY, OFFICE, ensure_student_access, get_or_404, require_roles
from app.core.time import today_local
from app.models import LicenceRecord, Student, TestBooking, TestResult, User
from app.models.enums import TestBookingStatus, TestOutcome, TestType
from app.services import licences as lic
from app.services.analytics_svc import licence_course_students, missing_documents
from app.services.audit import audit, notify

router = APIRouter(tags=["documents & licences"])


@router.get("/licences/records")
def licence_records(student_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    if student_id is None:
        if user.role_name.value not in ("ADMIN", "STAFF"):
            raise HTTPException(422, "student_id required")
        rows = db.scalars(select(LicenceRecord).order_by(LicenceRecord.id.desc()).limit(500))
        names = {s.id: s.full_name for s in db.scalars(select(Student))}
        return [{"id": r.id, "student_id": r.student_id, "student_name": names.get(r.student_id), "licence_type": r.licence_type.value,
                 "licence_no": r.licence_no, "issued_on": r.issued_on, "expires_on": r.expires_on} for r in rows]
    ensure_student_access(db, user, student_id)
    return lic.records_for(db, student_id)


@router.get("/documents/missing")
def missing(db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    """Active licence-course learners lacking any of the required document types (Settings)."""
    out = []
    for e, s in licence_course_students(db):
        m = missing_documents(db, s.id)
        if m:
            out.append({"student_id": s.id, "student_name": s.full_name, "phone": s.phone, "course": e.course.name, "missing": m})
    return {"required": rules.get("required_documents"), "learners": out}


class BookingIn(BaseModel):
    student_id: int
    enrollment_id: int | None = None
    test_type: TestType
    scheduled_on: date
    slot_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    rto_office: str | None = Field(default=None, max_length=80)
    application_no: str | None = Field(default=None, pattern=r"^[A-Za-z0-9/-]{3,40}$")


def booking_out(b: TestBooking, db: Session) -> dict:
    s = db.get(Student, b.student_id)
    return {"id": b.id, "student_id": s.id, "student_name": s.full_name, "enrollment_id": b.enrollment_id, "test_type": b.test_type.value,
            "scheduled_on": b.scheduled_on, "slot_time": b.slot_time, "rto_office": b.rto_office, "application_no": b.application_no,
            "status": b.status.value, "test_result_id": b.test_result_id}


@router.post("/tests/bookings", status_code=201)
def book_test(body: BookingIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    """Records a test slot booked with the RTO. Nothing is submitted to any government system from here."""
    s = get_or_404(db, Student, body.student_id)
    if body.scheduled_on < today_local():
        raise HTTPException(422, "Test date cannot be in the past")
    prior = db.scalars(select(TestResult).where(TestResult.student_id == s.id, TestResult.test_type == body.test_type)).all()
    if any(r.outcome == TestOutcome.PASS for r in prior):
        raise HTTPException(409, "Learner already passed this test")
    last_fail = max((r for r in prior if r.outcome == TestOutcome.FAIL), key=lambda r: r.test_date, default=None)
    if last_fail and last_fail.retest_eligible_on and body.scheduled_on < last_fail.retest_eligible_on:
        raise HTTPException(422, f"Retest not allowed before {last_fail.retest_eligible_on}")
    if db.scalar(select(TestBooking.id).where(TestBooking.student_id == s.id, TestBooking.test_type == body.test_type,
                                              TestBooking.status == TestBookingStatus.BOOKED)):
        raise HTTPException(409, "This learner already has an open booking for that test")
    b = TestBooking(**body.model_dump(), created_by=user.id)
    db.add(b)
    db.flush()
    audit(db, user.id, "test.booked", "test_booking", b.id, test_type=body.test_type.value)
    if s.user_id:
        notify(db, user_id=s.user_id, kind="TEST_BOOKED", title=f"{body.test_type.value.title()} test booked",
               body=f"{body.scheduled_on:%d %b %Y}" + (f" at {body.slot_time}" if body.slot_time else "") + (f", {body.rto_office}" if body.rto_office else ""),
               entity_type="test_booking", entity_id=b.id)
    db.commit()
    return booking_out(b, db)


@router.get("/tests/bookings")
def list_bookings(upcoming_only: bool = False, db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    q = select(TestBooking).order_by(TestBooking.scheduled_on.desc())
    if upcoming_only:
        q = q.where(TestBooking.status == TestBookingStatus.BOOKED, TestBooking.scheduled_on >= today_local())
    return [booking_out(b, db) for b in db.scalars(q.limit(300))]


@router.post("/tests/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    b = get_or_404(db, TestBooking, booking_id)
    if b.status != TestBookingStatus.BOOKED:
        raise HTTPException(409, f"Booking is {b.status.value.lower()}")
    b.status = TestBookingStatus.CANCELLED
    audit(db, user.id, "test.booking_cancelled", "test_booking", b.id)
    db.commit()
    return booking_out(b, db)
