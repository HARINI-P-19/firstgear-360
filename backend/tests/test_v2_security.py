"""Stage 0: privacy and security fixes (each one reproduced a finding from the inspection report)."""
from app.models.enums import RoleName
from tests.conftest import PW, future_slot, login


def book(client, staff, world, student="e1", instructor="i1", vehicle="c1", days=2, hh=9):
    r = client.post("/api/v1/lessons", headers=staff, json={"enrollment_id": world[student].id, "instructor_id": world[instructor].id,
                                                            "vehicle_id": world[vehicle].id, "start_at": future_slot(days, hh)})
    assert r.status_code == 201, r.text
    return r.json()


def test_instructor_sees_only_taught_students_and_own_lessons(client, staff, world):
    book(client, staff, world)                       # i1 teaches st
    book(client, staff, world, student="e2", instructor="i2", vehicle="c2", hh=11)  # st2 is taught by i2 only
    inst = login(client, RoleName.INSTRUCTOR)
    r = client.get("/api/v1/students", headers=inst).json()
    assert {s["id"] for s in r["items"]} == {world["st"].id}
    assert client.get(f"/api/v1/students/{world['st2'].id}", headers=inst).status_code == 403
    assert client.get(f"/api/v1/students/{world['st'].id}", headers=inst).status_code == 200
    lessons = client.get("/api/v1/lessons?limit=100", headers=inst).json()
    assert lessons and all(l["instructor_id"] == world["i1"].id for l in lessons)


def test_instructor_cannot_score_or_record_rto_for_strangers(client, staff, world):
    book(client, staff, world)
    inst = login(client, RoleName.INSTRUCTOR)
    r = client.post("/api/v1/skills/assessment", headers=inst, json={"student_id": world["st2"].id, "skill": "BRAKING", "score": 50})
    assert r.status_code == 403
    r = client.post("/api/v1/skills/assessment", headers=inst, json={"student_id": world["st"].id, "skill": "BRAKING", "score": 50,
                                                                    "source": "SYNTHETIC_DEMO"})
    assert r.status_code == 422
    assert client.post("/api/v1/skills/assessment", headers=inst, json={"student_id": world["st"].id, "skill": "BRAKING", "score": 50}).status_code == 201
    r = client.post("/api/v1/tests/results", headers=inst, json={"student_id": world["st"].id, "test_type": "LEARNER",
                                                                "test_date": "2026-01-05", "outcome": "PASS"})
    assert r.status_code == 403


def test_student_sees_only_own_instructors_masked_without_pay(client, staff, world):
    stu = login(client, RoleName.STUDENT)
    assert client.get("/api/v1/instructors", headers=stu).json() == []
    book(client, staff, world)
    rows = client.get("/api/v1/instructors", headers=stu).json()
    assert [r["id"] for r in rows] == [world["i1"].id]
    assert "per_lesson_pay" not in rows[0] and "licence_no" not in rows[0] and "user_id" not in rows[0]
    assert client.get("/api/v1/fleet/status", headers=stu).status_code == 403
    assert [v["id"] for v in client.get("/api/v1/vehicles", headers=stu).json()] == [world["c1"].id]


def test_login_throttling(client, world):
    for _ in range(5):
        assert client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": "wrong-pass"}).status_code == 401
    r = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": PW})
    assert r.status_code == 429


def test_cookie_session_requires_client_header_and_logout_everywhere_revokes(client, world):
    r = client.post("/api/v1/auth/login", json={"email": "staff@example.com", "password": PW})
    assert r.status_code == 200 and "fg360_session" in r.cookies
    token = r.json()["access_token"]
    assert client.get("/api/v1/auth/me").status_code == 200  # cookie only
    body = {"name": "Kiran Kumar", "phone": "9000000001", "source": "CALL"}
    assert client.post("/api/v1/enquiries", json=body).status_code == 403  # write without the client header
    assert client.post("/api/v1/enquiries", json=body, headers={"X-FG-Client": "web"}).status_code == 201
    assert client.post("/api/v1/auth/logout?everywhere=true", headers={"X-FG-Client": "web"}).status_code == 204
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_health_read_does_not_write(client, staff, db, world):
    from sqlalchemy import func, select
    from app.models import VehicleHealthSnapshot
    client.get("/api/v1/vehicles/health", headers=staff)
    n = db.scalar(select(func.count()).select_from(VehicleHealthSnapshot))
    client.get("/api/v1/vehicles/health", headers=staff)
    assert db.scalar(select(func.count()).select_from(VehicleHealthSnapshot)) == n


def test_role_notifications_are_read_per_user(client, admin, world):
    r = client.post("/api/v1/users", headers=admin, json={"email": "owner2@example.com", "full_name": "Second Owner", "role": "ADMIN",
                                                         "password": "Another@123"})
    assert r.status_code == 201
    admin2 = {"Authorization": "Bearer " + client.post("/api/v1/auth/login", json={"email": "owner2@example.com", "password": "Another@123"}).json()["access_token"]}
    client.post(f"/api/v1/vehicles/{world['c1'].id}/incident", headers=admin, json={"description": "Flat tyre"})
    mine = [n for n in client.get("/api/v1/notifications", headers=admin).json() if n["kind"] == "VEHICLE_BREAKDOWN"]
    assert mine
    client.post(f"/api/v1/notifications/{mine[0]['id']}/read", headers=admin)
    other = {n["id"]: n["read"] for n in client.get("/api/v1/notifications", headers=admin2).json()}
    assert other[mine[0]["id"]] is False


def test_invoice_numbers_follow_financial_year(client, staff, world):
    a = client.post(f"/api/v1/enrollments/{world['e1'].id}/invoice", headers=staff).json()["invoice_no"]
    b = client.post(f"/api/v1/enrollments/{world['e2'].id}/invoice", headers=staff).json()["invoice_no"]
    from app.services.billing import financial_year
    from app.core.time import today_local
    fy = financial_year(today_local())
    assert a == f"FG/{fy}/00001" and b == f"FG/{fy}/00002"


def test_forwarded_ip_only_trusted_from_proxy():
    from starlette.requests import Request
    from app.api.v1.auth import _client_ip

    def req(peer, xff=None):
        headers = [(b"x-forwarded-for", xff.encode())] if xff else []
        return Request({"type": "http", "headers": headers, "client": (peer, 1234)})

    assert _client_ip(req("127.0.0.1", "203.0.113.7, 10.0.0.1")) == "203.0.113.7"  # via the local Next.js proxy
    assert _client_ip(req("192.168.1.50", "203.0.113.7")) == "192.168.1.50"  # direct caller cannot pick its address
    assert _client_ip(req("127.0.0.1")) == "127.0.0.1"
