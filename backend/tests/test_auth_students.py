from app.models.enums import RoleName
from tests.conftest import PW, login


def test_login_and_me(client):
    h = login(client, RoleName.ADMIN)
    assert client.get("/api/v1/auth/me", headers=h).json()["role"] == "ADMIN"


def test_bad_password_rejected(client):
    r = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": "wrong-pass"})
    assert r.status_code == 401


def test_unauthenticated_and_forbidden(client):
    assert client.get("/api/v1/students").status_code == 401
    h = login(client, RoleName.STUDENT)
    assert client.get("/api/v1/students", headers=h).status_code == 403


def test_student_registration_with_enrollment(client, staff, world):
    r = client.post("/api/v1/students", headers=staff, json={
        "full_name": "Karthik Iyer", "phone": "+91 98765 12345", "date_of_birth": "2001-05-04", "course_id": world["tw"].id})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["phone"] == "9876512345"
    assert body["enrollments"][0]["lessons_remaining"] == 10
    assert body["enrollments"][0]["balance_due"] == "3500.00"


def test_registration_validation(client, staff):
    r = client.post("/api/v1/students", headers=staff, json={"full_name": "K9", "phone": "123", "date_of_birth": "2020-01-01"})
    assert r.status_code == 422
    fields = {e["field"] for e in r.json()["errors"]}
    assert {"full_name", "phone", "date_of_birth"} <= fields


def test_duplicate_registration(client, staff):
    data = {"full_name": "Asha Krishnan", "phone": "9123456780", "date_of_birth": "2000-01-01"}
    assert client.post("/api/v1/students", headers=staff, json=data).status_code == 409


def test_student_sees_only_self(client, world):
    h = login(client, RoleName.STUDENT)
    assert client.get(f"/api/v1/students/{world['st'].id}", headers=h).status_code == 200
    assert client.get(f"/api/v1/students/{world['st2'].id}", headers=h).status_code == 403


def test_enquiry_conversion(client, staff, world):
    e = client.post("/api/v1/enquiries", headers=staff, json={"name": "Meera Nair", "phone": "9000000001", "source": "WHATSAPP"}).json()
    r = client.post(f"/api/v1/enquiries/{e['id']}/convert", headers=staff,
                    json={"full_name": "Meera Nair", "phone": "9000000001", "date_of_birth": "1998-02-02", "course_id": world["cl"].id})
    assert r.status_code == 201
    lst = client.get("/api/v1/enquiries", headers=staff).json()["items"]
    assert lst[0]["status"] == "CONVERTED"
