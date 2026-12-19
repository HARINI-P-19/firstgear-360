from datetime import date, timedelta

from app.core.time import now_utc
from app.models import Lesson, MaintenanceRecord, RouteSegment
from app.models.enums import MaintenanceKind, SkillCode, SlopeCategory, VerificationStatus
from app.services import billing, skills as skill_svc, vehicle_health
from tests.conftest import future_slot


def test_optimizer_respects_hard_constraints(client, staff, world):
    reqs = [{"enrollment_id": world["e1"].id, "preferred_start": future_slot(hh=7)},
            {"enrollment_id": world["e2"].id, "preferred_start": future_slot(hh=7)}]
    r = client.post("/api/v1/scheduling/optimize", headers=staff, json={"requests": reqs, "time_limit_s": 3}).json()
    assert len(r["assignments"]) == 2
    a, b = r["assignments"]
    assert a["instructor_id"] != b["instructor_id"] or a["start_at"] != b["start_at"]
    assert a["vehicle_id"] != b["vehicle_id"] or a["start_at"] != b["start_at"]
    assert all(x["instructor_id"] != world["i3"].id for x in r["assignments"])  # scooter-only instructor never used
    applied = client.post("/api/v1/scheduling/apply", headers=staff, json={"assignments": [
        {k: x[k] for k in ("enrollment_id", "instructor_id", "vehicle_id", "start_at")} for x in r["assignments"]]})
    assert applied.status_code == 201


def test_breakdown_proposes_then_applies(client, staff, admin, world):
    l = client.post("/api/v1/lessons", headers=staff, json={"enrollment_id": world["e1"].id, "instructor_id": world["i1"].id,
                                                            "vehicle_id": world["c1"].id, "start_at": future_slot()}).json()
    inc = client.post(f"/api/v1/vehicles/{world['c1'].id}/incident", headers=staff, json={"description": "Clutch failure", "simulated": True}).json()
    p = inc["proposal"]
    assert p["status"] == "PROPOSED" and p["changes"][0]["to"]["vehicle_code"] == "FG-C02"
    lessons = client.get("/api/v1/lessons", headers=staff).json()
    assert lessons[0]["vehicle_id"] == world["c1"].id  # nothing changed before confirmation
    client.post(f"/api/v1/scheduling/reallocations/{p['id']}/apply", headers=admin)
    assert client.get("/api/v1/lessons", headers=staff).json()[0]["vehicle_code"] == "FG-C02"
    # broken vehicle can't be booked
    r = client.post("/api/v1/lessons", headers=staff, json={"enrollment_id": world["e2"].id, "instructor_id": world["i2"].id,
                                                            "vehicle_id": world["c1"].id, "start_at": future_slot(days=3)})
    assert r.status_code == 409


def test_vehicle_health_scoring(db, world):
    v = world["c1"]
    assert vehicle_health.score_vehicle(v, [], date.today())["status"] == "HEALTHY"
    v.insurance_expires_on = date.today() - timedelta(days=1)
    r = vehicle_health.score_vehicle(v, [], date.today())
    assert r["status"] == "UNSAFE" and r["penalties"]["compliance"] == 40
    v.insurance_expires_on = date.today() + timedelta(days=100)
    v.last_service_km = v.odometer_km - 7000
    r = vehicle_health.score_vehicle(v, [], date.today())
    assert r["status"] == "MAINTENANCE_DUE" and 15 <= r["penalties"]["service"] <= 30
    bd = MaintenanceRecord(vehicle_id=v.id, kind=MaintenanceKind.BREAKDOWN, description="x", occurred_at=now_utc(), resolved=False)
    assert vehicle_health.score_vehicle(v, [bd], date.today())["status"] == "UNDER_REPAIR"
    r = vehicle_health.score_vehicle(v, [bd] * 5, date.today())
    assert 0 <= r["score"] <= 100 and all(0 <= p <= 40 for p in r["penalties"].values())


def test_skill_history_and_ewma(db, world):
    sid = world["st"].id
    skill_svc.record(db, student_id=sid, skill=SkillCode.HILL_START, score=20, source="INSTRUCTOR", assessor_user_id=None)
    cur = skill_svc.record(db, student_id=sid, skill=SkillCode.HILL_START, score=80, source="INSTRUCTOR", assessor_user_id=None)
    assert cur.score == round(0.6 * 80 + 0.4 * 20, 1) and cur.assessments_count == 2
    db.commit()
    from app.models import SkillAssessment
    assert db.query(SkillAssessment).filter_by(student_id=sid).count() == 2  # history kept
    assert cur.level == 1  # 56 < 70: no advance


def test_level_four_requires_approval(client, staff, world, db):
    sid = world["st"].id
    for _ in range(4):
        skill_svc.record(db, student_id=sid, skill=SkillCode.HILL_START, score=95, source="INSTRUCTOR", assessor_user_id=None)
    db.commit()
    prof = skill_svc.profile(db, sid)
    assert prof[SkillCode.HILL_START]["level"] == 3
    r = client.post(f"/api/v1/skills/{sid}/level", headers=staff, json={"skill": "HILL_START", "level": 4})
    assert r.json()["level"] == 4


def _seg(code, slope, exposure, risk=0.1, verified=True, tc=2):
    path = [[13.08, 80.21], [13.081, 80.211]]
    return RouteSegment(code=code, name=code, path=path, start_lat=13.08, start_lng=80.21, length_m=150, road_type="RESIDENTIAL",
                        slope=slope, traffic_complexity=tc, road_width_m=8, exposure=exposure, safety_risk=risk,
                        allowed_vehicle_types=["CAR"], verification_status=VerificationStatus.VERIFIED if verified else VerificationStatus.PENDING)


def test_route_scoring_differs_by_weakness(client, staff, world, db):
    db.add_all([_seg("SEG-FLAT", SlopeCategory.FLAT, {"CLUTCH_CONTROL": 0.9, "HILL_START": 0.3}),
                _seg("SEG-HILL", SlopeCategory.GENTLE, {"HILL_START": 1.0}),
                _seg("SEG-PARK", SlopeCategory.FLAT, {"REVERSE_PARKING": 1.0}),
                _seg("SEG-UNVERIFIED", SlopeCategory.FLAT, {"REVERSE_PARKING": 1.0}, verified=False)])
    a, b = world["st"].id, world["st2"].id
    for sk, sc in {"HILL_START": 25, "REVERSE_PARKING": 80, "CLUTCH_CONTROL": 40}.items():
        skill_svc.record(db, student_id=a, skill=SkillCode(sk), score=sc, source="INSTRUCTOR", assessor_user_id=None)
    for sk, sc in {"HILL_START": 90, "REVERSE_PARKING": 30, "CLUTCH_CONTROL": 85}.items():
        skill_svc.record(db, student_id=b, skill=SkillCode(sk), score=sc, source="INSTRUCTOR", assessor_user_id=None)
    db.commit()
    ra = client.post("/api/v1/routes/recommend", headers=staff, json={"student_id": a}).json()
    rb = client.post("/api/v1/routes/recommend", headers=staff, json={"student_id": b}).json()
    assert ra["primary_segment"] == "SEG-FLAT"           # level-1 learner: flat-ground clutch work, no slopes yet
    assert "SEG-HILL" not in [s["code"] for s in ra["segments"]]
    assert rb["primary_segment"] == "SEG-PARK"
    assert all(s["code"] != "SEG-UNVERIFIED" for s in ra["segments"] + rb["segments"])
    assert "Reverse Parking" in next(s for s in rb["segments"] if s["code"] == "SEG-PARK")["why"]


def test_test_failure_analysis(client, staff, world, db):
    sid = world["st"].id
    skill_svc.record(db, student_id=sid, skill=SkillCode.HILL_START, score=30, source="INSTRUCTOR", assessor_user_id=None)
    db.commit()
    r = client.post("/api/v1/tests/results", headers=staff, json={
        "student_id": sid, "test_type": "DRIVING", "test_date": date.today().isoformat(), "outcome": "FAIL",
        "failure_reasons": [{"skill": "HILL_START", "severity": 3}, {"skill": "CLUTCH_CONTROL", "severity": 2}]})
    assert r.status_code == 201 and r.json()["retest_eligible_on"]
    an = client.post("/api/v1/tests/analyze", headers=staff, json={"student_id": sid}).json()
    assert an["recommendation"]["weak_skills"][:2] == ["HILL_START", "CLUTCH_CONTROL"]
    assert an["official_results"][0]["outcome"] == "FAIL"
    assert "do not predict" in an["recommendation"]["disclaimer"]


def test_failed_test_requires_reason(client, staff, world):
    r = client.post("/api/v1/tests/results", headers=staff, json={"student_id": world["st"].id, "test_type": "DRIVING",
                                                                  "test_date": date.today().isoformat(), "outcome": "FAIL"})
    assert r.status_code == 422


def test_gst_split():
    s = billing.gst_split(__import__("decimal").Decimal("7500"), __import__("decimal").Decimal("18"))
    assert s["taxable_value"] + s["cgst"] + s["sgst"] == s["total"]
    assert str(s["taxable_value"]) == "6355.93"


def test_partial_payment_and_overpayment(client, staff, world):
    eid = world["e1"].id
    r = client.post("/api/v1/payments", headers=staff, json={"enrollment_id": eid, "amount": "3000", "method": "CASH"})
    assert r.status_code == 201 and float(r.json()["balance_due"]) == 4500.0
    assert client.post("/api/v1/payments", headers=staff, json={"enrollment_id": eid, "amount": "5000", "method": "CASH"}).status_code == 422
    assert client.post("/api/v1/payments", headers=staff, json={"enrollment_id": eid, "amount": "100", "method": "UPI"}).status_code == 422
    inv = client.post(f"/api/v1/enrollments/{eid}/invoice", headers=staff).json()
    assert inv["invoice_no"].startswith("FG/") and float(inv["total"]) == 7500.0


def test_accessibility_requires_consent_and_privacy(client, staff, world):
    from app.models.enums import RoleName
    from tests.conftest import login
    r = client.post("/api/v1/accessibility/profile", headers=staff, json={"student_id": world["st"].id, "consent_given": False, "needs": ["HEARING_IMPAIRMENT"]})
    assert r.status_code == 422
    client.post("/api/v1/accessibility/profile", headers=staff, json={"student_id": world["st2"].id, "consent_given": True, "needs": ["HEARING_IMPAIRMENT"]})
    inst = login(client, RoleName.INSTRUCTOR)  # never taught st2
    assert client.get(f"/api/v1/accessibility/profile/{world['st2'].id}", headers=inst).status_code == 403
    assert client.get(f"/api/v1/accessibility/matches/{world['st2'].id}", headers=staff).status_code == 409  # unverified


def test_fleet_location_ingest(client, staff, world):
    r = client.post("/api/v1/fleet/location", headers={"X-Device-Key": "dev-fleet-key"},
                    json={"vehicle_code": "FG-C01", "lat": 13.08, "lng": 80.21, "source": "CARLA_SIM"})
    assert r.status_code == 201
    assert client.post("/api/v1/fleet/location", headers={"X-Device-Key": "wrong"},
                       json={"vehicle_code": "FG-C01", "lat": 13.08, "lng": 80.21, "source": "GPS"}).status_code == 401
    assert client.post("/api/v1/fleet/location", headers=staff,
                       json={"vehicle_code": "FG-C01", "lat": 113.0, "lng": 80.21, "source": "GPS"}).status_code == 422
    st = client.get("/api/v1/fleet/status", headers=staff).json()
    c1 = next(v for v in st["vehicles"] if v["code"] == "FG-C01")
    assert c1["location"]["source"] == "CARLA_SIM" and not c1["location"]["stale"]
    assert next(v for v in st["vehicles"] if v["code"] == "FG-C02")["location_missing"]
