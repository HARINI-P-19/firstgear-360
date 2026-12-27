"""Inspections block allocation, runtime settings, finance (refunds, fee purposes), reports, portals."""
from app.models.enums import RoleName
from tests.conftest import future_slot, login

ITEMS = ["TYRES", "BRAKES", "LIGHTS", "ENGINE_INDICATORS", "MIRRORS", "FUEL", "CLUTCH", "DOCUMENTS"]


def checklist(**bad):
    return {k: ({"status": bad[k], "note": "worn out"} if k in bad else {"status": "OK"}) for k in ITEMS}


def try_book(client, staff, world, vehicle="c1", days=2, hh=9):
    return client.post("/api/v1/lessons", headers=staff, json={"enrollment_id": world["e1"].id, "instructor_id": world["i1"].id,
                                                               "vehicle_id": world[vehicle].id, "start_at": future_slot(days, hh)})


def test_failed_inspection_blocks_until_cleared(client, staff, world):
    inst = login(client, RoleName.INSTRUCTOR)
    r = client.post(f"/api/v1/vehicles/{world['c1'].id}/inspections", headers=inst, json={"items": {"TYRES": {"status": "OK"}}})
    assert r.status_code == 422  # the checklist must cover every item
    r = client.post(f"/api/v1/vehicles/{world['c1'].id}/inspections", headers=inst, json={"items": {**checklist(), "BRAKES": {"status": "FAIL"}}})
    assert r.status_code == 422 and "Describe the defect" in r.text
    r = client.post(f"/api/v1/vehicles/{world['c1'].id}/inspections", headers=inst, json={"items": checklist(BRAKES="FAIL"), "fuel_level_pct": 40})
    assert r.status_code == 201 and r.json()["result"] == "FAIL" and not r.json()["cleared"]
    insp = r.json()["id"]
    b = try_book(client, staff, world)
    assert b.status_code == 409 and "failed an inspection" in b.text
    assert client.post(f"/api/v1/inspections/{insp}/clear", headers=inst, json={"note": "Brake pads replaced"}).status_code == 403
    assert client.post(f"/api/v1/inspections/{insp}/clear", headers=staff, json={"note": "Brake pads replaced"}).status_code == 200
    assert try_book(client, staff, world).status_code == 201


def test_inspection_photo_upload_checks_type(client, world):
    import io
    from PIL import Image
    inst = login(client, RoleName.INSTRUCTOR)
    insp = client.post(f"/api/v1/vehicles/{world['c2'].id}/inspections", headers=inst, json={"items": checklist(TYRES="ATTENTION")}).json()
    assert insp["result"] == "ATTENTION"
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), (200, 30, 30)).save(buf, format="PNG")
    r = client.post(f"/api/v1/inspections/{insp['id']}/photos", headers=inst, files=[("files", ("tyre.png", buf.getvalue(), "image/png"))])
    assert r.status_code == 201 and len(r.json()["photos"]) == 1
    r = client.post(f"/api/v1/inspections/{insp['id']}/photos", headers=inst, files=[("files", ("x.txt", b"not an image" * 20, "text/plain"))])
    assert r.status_code == 415


def test_settings_change_late_cancel_rule(client, admin, staff, world):
    l = try_book(client, staff, world, days=1, hh=9).json()
    assert client.put("/api/v1/settings/late_cancel_hours", headers=staff, json={"value": 48}).status_code == 403
    assert client.put("/api/v1/settings/late_cancel_hours", headers=admin, json={"value": 99}).status_code == 422
    r = client.put("/api/v1/settings/late_cancel_hours", headers=admin, json={"value": 48})
    assert r.status_code == 200 and r.json()["value"] == 48 and r.json()["overridden"]
    r = client.post(f"/api/v1/lessons/{l['id']}/cancel", headers=staff, json={"reason": "Learner busy"})
    assert r.json()["status"] == "LATE_CANCELLED"  # under 48 h now counts as used
    assert client.delete("/api/v1/settings/late_cancel_hours", headers=admin).json()["value"] == 3


def test_refunds_and_fee_purposes(client, admin, staff, world):
    e = world["e1"].id
    p = client.post("/api/v1/payments", headers=staff, json={"enrollment_id": e, "amount": "7500", "method": "CASH"}).json()
    assert p["balance_due"] == "0.00" or float(p["balance_due"]) == 0
    # a test fee is a separate charge: allowed even though the course is fully paid
    r = client.post("/api/v1/payments", headers=staff, json={"enrollment_id": e, "amount": "450", "method": "CASH", "purpose": "TEST_FEE"})
    assert r.status_code == 201
    assert client.post("/api/v1/refunds", headers=staff, json={"payment_id": p["id"], "amount": "100", "method": "CASH", "reason": "x y z"}).status_code == 403
    assert client.post("/api/v1/refunds", headers=admin, json={"payment_id": p["id"], "amount": "9000", "method": "CASH", "reason": "Too much"}).status_code == 422
    assert client.post("/api/v1/refunds", headers=admin, json={"payment_id": p["id"], "amount": "1500", "method": "UPI", "reason": "Course downgrade"}).status_code == 422
    r = client.post("/api/v1/refunds", headers=admin, json={"payment_id": p["id"], "amount": "1500", "method": "CASH", "reason": "Course downgrade"})
    assert r.status_code == 201
    enr = client.get(f"/api/v1/enrollments/{e}", headers=staff).json()
    assert float(enr["amount_paid"]) == 6000.0 and float(enr["balance_due"]) == 1500.0
    s = client.get("/api/v1/finance/summary", headers=staff).json()
    assert s["income_total"] == 7950.0 and s["refunds_total"] == 1500.0


def test_every_report_runs_and_exports_csv(client, staff, world):
    try_book(client, staff, world)
    keys = [r["key"] for r in client.get("/api/v1/reports", headers=staff).json()]
    assert len(keys) == 10
    for k in keys:
        r = client.get(f"/api/v1/reports/{k}", headers=staff)
        assert r.status_code == 200, (k, r.text)
        assert len(r.json()["columns"]) >= 3
    r = client.get("/api/v1/reports/instructor-workload?format=csv", headers=staff)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and "Instructor" in r.text


def test_client_portal(client, staff, world):
    try_book(client, staff, world, days=2)
    stu = login(client, RoleName.STUDENT)
    o = client.get("/api/v1/client/overview", headers=stu).json()
    assert o["student"]["id"] == world["st"].id and o["next_lesson"] and "per_lesson_pay" not in o["instructor"]
    assert o["vehicle"]["code"] == "FG-C01"
    assert client.get("/api/v1/client/progress", headers=stu).status_code == 200
    t = client.get("/api/v1/client/tracking", headers=stu).json()
    assert t["active"] is False  # lesson is two days away: no tracking
    assert client.get("/api/v1/client/licence", headers=stu).status_code == 200
    c = client.get("/api/v1/client/courses", headers=stu).json()
    assert c["enrollments"] and c["catalog"]
    r = client.post("/api/v1/client/course-requests", headers=stu, json={"course_id": world["tw"].id})
    assert r.status_code == 201
    assert client.post("/api/v1/client/course-requests", headers=stu, json={"course_id": world["tw"].id}).status_code == 409
    inst = login(client, RoleName.INSTRUCTOR)
    assert client.get("/api/v1/client/overview", headers=inst).status_code == 403


def test_tracking_only_during_the_lesson_window(client, staff, db, world):
    from datetime import timedelta
    import app.models as m
    from app.core.time import now_utc
    from app.models.enums import LessonStatus, LocationSource
    now = now_utc()
    l = m.Lesson(enrollment_id=world["e1"].id, student_id=world["st"].id, instructor_id=world["i1"].id, vehicle_id=world["c1"].id,
                 start_at=now - timedelta(minutes=10), end_at=now + timedelta(minutes=35), status=LessonStatus.SCHEDULED)
    db.add(l)
    db.add(m.VehicleLocation(vehicle_id=world["c1"].id, lat=13.08, lng=80.21, source=LocationSource.DEMO_SIM, recorded_at=now - timedelta(hours=3)))
    db.commit()
    stu = login(client, RoleName.STUDENT)
    t = client.get("/api/v1/client/tracking", headers=stu).json()
    assert t["active"] and t["location"] is None  # a position from before the lesson window is never shown
    db.add(m.VehicleLocation(vehicle_id=world["c1"].id, lat=13.09, lng=80.22, source=LocationSource.DEMO_SIM, recorded_at=now))
    db.commit()
    t = client.get("/api/v1/client/tracking", headers=stu).json()
    assert t["location"]["lat"] == 13.09 and t["location"]["simulated"] is True


def test_instructor_portal(client, staff, world):
    try_book(client, staff, world)
    inst = login(client, RoleName.INSTRUCTOR)
    o = client.get("/api/v1/instructor/overview", headers=inst).json()
    assert o["assigned_students"] == 1 and o["upcoming_lessons"] == 1
    assert [s["id"] for s in client.get("/api/v1/instructor/students", headers=inst).json()] == [world["st"].id]
    assert client.get(f"/api/v1/instructor/students/{world['st2'].id}", headers=inst).status_code == 403
    assert client.get("/api/v1/instructor/vehicles", headers=inst).status_code == 200
    assert client.get("/api/v1/instructor/pending", headers=inst).status_code == 200


def test_management_dashboard_has_alerts_and_counts(client, staff, world):
    d = client.get("/api/v1/analytics/dashboard", headers=staff).json()
    for k in ("total_students", "instructors_available", "vehicles_available", "new_enquiries", "lessons_cancelled_today"):
        assert k in d["kpis"]
    assert isinstance(d["alerts"], list)
    assert client.get("/api/v1/analytics/intelligence", headers=staff).status_code == 200
