"""Tests run against a SEPARATE database (TEST_DATABASE_URL, default firstgear_test) that is dropped and rebuilt
for every test, so test data can never contaminate real or demo records."""
import os
from datetime import date, datetime, time, timedelta
from decimal import Decimal

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://firstgear:firstgear@localhost:5432/firstgear_test")
os.environ["ENVIRONMENT"] = "test"
os.environ["OLLAMA_URL"] = "http://127.0.0.1:9"  # unreachable on purpose -> fallback paths
os.environ["UPLOAD_DIR"] = "/tmp/firstgear-test-uploads"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.security import hash_password
from app.core.time import local_tz
import app.models as m
from app.models.enums import RoleName, VehicleType

assert "test" in get_settings().database_url, "Refusing to run tests against a non-test database"
PW = "Test@12345"


@pytest.fixture()
def db():
    with engine.begin() as c:
        c.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    from app.core import rules
    rules.invalidate()
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture()
def world(db):
    """Minimal school: 2 car instructors, 1 scooter instructor, 2 cars (one adapted), 1 scooter, courses, students."""
    roles = {r: m.Role(name=r) for r in RoleName}
    db.add_all(roles.values())
    db.flush()
    users = {}
    for r in RoleName:
        u = m.User(email=f"{r.value.lower()}@example.com", full_name=f"{r.value.title()} User", password_hash=hash_password(PW), role_id=roles[r].id)
        db.add(u)
        users[r] = u
    db.flush()
    cl = m.Course(code="CL", name="Car Learner", vehicle_type=VehicleType.CAR, lesson_count=2, lesson_minutes=45, price=Decimal("7500"))
    tw = m.Course(code="TW", name="Two-Wheeler", vehicle_type=VehicleType.SCOOTER, lesson_count=10, lesson_minutes=30, price=Decimal("3500"))
    ref = m.Course(code="REF", name="Refresher", vehicle_type=VehicleType.CAR, lesson_count=0, lesson_minutes=60, price=Decimal("700"), per_lesson_price=Decimal("700"))
    db.add_all([cl, tw, ref])
    i1 = m.Instructor(full_name="Ravi Shankar", phone="9876543210", can_teach_car=True, user_id=users[RoleName.INSTRUCTOR].id)
    i2 = m.Instructor(full_name="Fathima Begum", phone="9876543211", can_teach_car=True, accessibility_certified=True)
    i3 = m.Instructor(full_name="Selvi Murugan", phone="9876543212", can_teach_car=False, can_teach_scooter=True)
    db.add_all([i1, i2, i3])
    today = date.today()
    c1 = m.Vehicle(code="FG-C01", registration_no="TN09AB1001", vehicle_type=VehicleType.CAR, make_model="Swift", odometer_km=10000,
                   last_service_on=today - timedelta(days=10), last_service_km=9500, insurance_expires_on=today + timedelta(days=200),
                   puc_expires_on=today + timedelta(days=100))
    c2 = m.Vehicle(code="FG-C02", registration_no="TN09AB1002", vehicle_type=VehicleType.CAR, make_model="i20 AT", odometer_km=10000,
                   last_service_on=today - timedelta(days=10), last_service_km=9500, insurance_expires_on=today + timedelta(days=200),
                   puc_expires_on=today + timedelta(days=100))
    s1 = m.Vehicle(code="FG-S01", registration_no="TN09SC2001", vehicle_type=VehicleType.SCOOTER, make_model="Activa", odometer_km=5000,
                   last_service_on=today - timedelta(days=10), last_service_km=4800, insurance_expires_on=today + timedelta(days=200))
    db.add_all([c1, c2, s1])
    db.flush()
    db.add(m.VehicleAdaptation(vehicle_id=c2.id, adaptation="PEDAL_EXTENSIONS", is_verified=True, verified_by="Workshop"))
    st = m.Student(full_name="Asha Krishnan", phone="9123456780", date_of_birth=date(2000, 1, 1), user_id=users[RoleName.STUDENT].id)
    st2 = m.Student(full_name="Bala Murugan", phone="9123456781", date_of_birth=date(1999, 1, 1))
    db.add_all([st, st2])
    db.flush()
    e1 = m.Enrollment(student_id=st.id, course_id=cl.id, lessons_included=2, fee_total=Decimal("7500"))
    e2 = m.Enrollment(student_id=st2.id, course_id=cl.id, lessons_included=2, fee_total=Decimal("7500"))
    db.add_all([e1, e2])
    db.commit()
    return {"users": users, "cl": cl, "tw": tw, "ref": ref, "i1": i1, "i2": i2, "i3": i3, "c1": c1, "c2": c2, "s1": s1,
            "st": st, "st2": st2, "e1": e1, "e2": e2}


def login(client: TestClient, role: RoleName) -> dict:
    r = client.post("/api/v1/auth/login", json={"email": f"{role.value.lower()}@example.com", "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def client(world):
    from app.main import app
    return TestClient(app)


@pytest.fixture()
def admin(client):
    return login(client, RoleName.ADMIN)


@pytest.fixture()
def staff(client):
    return login(client, RoleName.STAFF)


def future_slot(days: int = 2, hh: int = 9, mm: int = 0) -> str:
    return datetime.combine(date.today() + timedelta(days=days), time(hh, mm), local_tz()).isoformat()
