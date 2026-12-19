from datetime import timedelta

from app.core.time import now_utc
from app.models import Lesson
from app.models.enums import LessonStatus, RoleName
from tests.conftest import future_slot, login


def book(client, h, world, **kw):
    body = {"enrollment_id": world["e1"].id, "instructor_id": world["i1"].id, "vehicle_id": world["c1"].id, "start_at": future_slot()}
    body.update(kw)
    return client.post("/api/v1/lessons", headers=h, json=body)


def test_book_lesson_and_countdown(client, staff, world):
    r = book(client, staff, world)
    assert r.status_code == 201, r.text
    e = client.get(f"/api/v1/enrollments/{world['e1'].id}", headers=staff).json()
    assert e["lessons_used"] == 1 and e["lessons_remaining"] == 1


def test_instructor_double_booking_blocked(client, staff, world):
    assert book(client, staff, world).status_code == 201
    r = book(client, staff, world, enrollment_id=world["e2"].id, vehicle_id=world["c2"].id, start_at=future_slot(mm=30))
    assert r.status_code == 409
    assert any("Instructor already booked" in v for v in r.json()["detail"]["violations"])


def test_vehicle_double_booking_blocked(client, staff, world):
    assert book(client, staff, world).status_code == 201
    r = book(client, staff, world, enrollment_id=world["e2"].id, instructor_id=world["i2"].id)
    assert r.status_code == 409
    assert any("Vehicle already booked" in v for v in r.json()["detail"]["violations"])


def test_database_exclusion_constraint(db, world):
    """Even if application checks were bypassed, PostgreSQL rejects overlapping bookings."""
    import pytest
    from sqlalchemy.exc import IntegrityError
    st = now_utc() + timedelta(days=1)
    db.add(Lesson(enrollment_id=world["e1"].id, student_id=world["st"].id, instructor_id=world["i1"].id, vehicle_id=world["c1"].id,
                  start_at=st, end_at=st + timedelta(minutes=45)))
    db.commit()
    db.add(Lesson(enrollment_id=world["e2"].id, student_id=world["st2"].id, instructor_id=world["i2"].id, vehicle_id=world["c1"].id,
                  start_at=st + timedelta(minutes=10), end_at=st + timedelta(minutes=55)))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_working_hours_and_qualification(client, staff, world):
    r = book(client, staff, world, start_at=future_slot(hh=19, mm=30))
    assert r.status_code == 409 and any("working hours" in v for v in r.json()["detail"]["violations"])
    r = book(client, staff, world, instructor_id=world["i3"].id)
    assert any("not qualified" in v for v in r.json()["detail"]["violations"])
    r = book(client, staff, world, vehicle_id=world["s1"].id)
    assert any("SCOOTER" in v for v in r.json()["detail"]["violations"])


def test_unavailable_instructor(client, staff, world):
    client.post(f"/api/v1/scheduling/instructors/{world['i1'].id}/availability", headers=staff, json={"available": False, "reason": "Sick leave"})
    r = book(client, staff, world)
    assert any("unavailable" in v for v in r.json()["detail"]["violations"])


def test_cancellation_policy(client, staff, world, db):
    r = book(client, staff, world).json()
    ok = client.post(f"/api/v1/lessons/{r['id']}/cancel", headers=staff, json={"reason": "Exam"}).json()
    assert ok["status"] == "CANCELLED"
    e = client.get(f"/api/v1/enrollments/{world['e1'].id}", headers=staff).json()
    assert e["lessons_used"] == 0
    # late cancellation (< 3h) counts as used
    soon = now_utc() + timedelta(hours=2)
    l = Lesson(enrollment_id=world["e1"].id, student_id=world["st"].id, instructor_id=world["i2"].id, vehicle_id=world["c2"].id,
               start_at=soon, end_at=soon + timedelta(minutes=45))
    db.add(l)
    db.commit()
    late = client.post(f"/api/v1/lessons/{l.id}/cancel", headers=staff, json={"reason": "Traffic"}).json()
    assert late["status"] == "LATE_CANCELLED"
    assert client.get(f"/api/v1/enrollments/{world['e1'].id}", headers=staff).json()["lessons_used"] == 1


def test_extra_lesson_billing(client, staff, world):
    assert book(client, staff, world, start_at=future_slot(hh=7)).status_code == 201
    assert book(client, staff, world, start_at=future_slot(hh=8)).status_code == 201
    r = book(client, staff, world, start_at=future_slot(hh=10))
    assert r.status_code == 402
    r = book(client, staff, world, start_at=future_slot(hh=10), allow_extra=True)
    assert r.status_code == 201 and r.json()["is_extra"]
    e = client.get(f"/api/v1/enrollments/{world['e1'].id}", headers=staff).json()
    assert e["extra_lessons_purchased"] == 1 and e["amount_billed"] == "7950.00"


def test_accessibility_requires_verified_adaptation(client, staff, world):
    client.post("/api/v1/accessibility/profile", headers=staff, json={"student_id": world["st"].id, "consent_given": True, "needs": ["SHORT_STATURE"]})
    client.post(f"/api/v1/accessibility/profile/{world['st'].id}/verify", headers=staff,
                json={"approve": True, "verifier_name": "Dr Occupational Therapist", "required_adaptations": ["PEDAL_EXTENSIONS"]})
    r = book(client, staff, world)  # FG-C01 has no adaptation; i1 not certified
    v = r.json()["detail"]["violations"]
    assert any("lacks verified adaptations" in x for x in v) and any("accessibility-certified" in x for x in v)
    assert book(client, staff, world, instructor_id=world["i2"].id, vehicle_id=world["c2"].id).status_code == 201
