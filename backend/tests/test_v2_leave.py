"""Sick leave, recovery queue priority, offers (first to accept wins), instructor leave and substitution."""
from datetime import date, timedelta
from decimal import Decimal

import app.models as m
from app.models.enums import QueueSource, QueueStatus, RoleName, VehicleType
from tests.conftest import future_slot, login


def lesson(client, staff, world, enr, instructor="i1", vehicle="c1", days=2, hh=9):
    r = client.post("/api/v1/lessons", headers=staff, json={"enrollment_id": enr.id, "instructor_id": world[instructor].id,
                                                            "vehicle_id": world[vehicle].id, "start_at": future_slot(days, hh)})
    assert r.status_code == 201, r.text
    return r.json()


def extra_students(db, world, n):
    out = []
    for k in range(n):
        s = m.Student(full_name=f"Queue Learner {chr(65 + k)}", phone=f"90000001{k:02d}", date_of_birth=date(2000, 1, 1))
        db.add(s)
        db.flush()
        e = m.Enrollment(student_id=s.id, course_id=world["cl"].id, lessons_included=5, fee_total=Decimal("7500"))
        db.add(e)
        db.flush()
        out.append((s, e))
    db.commit()
    return out


def test_sick_leave_portal_approval_releases_slot_to_highest_priority(client, staff, db, world):
    from app.core import rules
    l = lesson(client, staff, world, world["e1"])
    (sw, ew), (ss, es) = extra_students(db, world, 2)
    # waiting-list learner joined first, school-missed learner later: priority beats waiting time
    db.add(m.SlotRecoveryEntry(student_id=sw.id, enrollment_id=ew.id, source=QueueSource.WAITLIST, priority=3))
    db.commit()
    db.add(m.SlotRecoveryEntry(student_id=ss.id, enrollment_id=es.id, source=QueueSource.SCHOOL_MISSED, priority=2))
    db.add(m.AppSetting(key="offer_candidates", value=1))
    db.commit()
    rules.invalidate()

    stu = login(client, RoleName.STUDENT)
    r = client.post("/api/v1/leave/sick", headers=stu, json={"lesson_id": l["id"], "reason": "Fever"})
    assert r.status_code == 201 and r.json()["method"] == "PORTAL" and r.json()["status"] == "PENDING"
    assert client.post("/api/v1/leave/sick", headers=stu, json={"lesson_id": l["id"], "reason": "Again"}).status_code == 409

    r = client.post(f"/api/v1/leave/sick/{r.json()['id']}/decide", headers=staff, json={"approve": True})
    assert r.status_code == 200 and r.json()["status"] == "APPROVED" and r.json()["charged"] is False
    assert r.json()["lesson_status"] == "CANCELLED"  # returned to balance by default policy

    queue = client.get("/api/v1/leave/queue", headers=staff).json()
    mine = [q for q in queue if q["student_id"] == world["st"].id]
    assert mine and mine[0]["priority"] == 1 and mine[0]["source"] == "SICK_LEAVE"
    offers = client.get("/api/v1/leave/offers", headers=staff).json()
    assert len(offers) == 1 and offers[0]["student_id"] == ss.id  # priority 2 offered before the older priority-3 entry


def test_instructor_reports_absence_on_behalf(client, staff, world):
    l = lesson(client, staff, world, world["e1"])
    inst = login(client, RoleName.INSTRUCTOR)
    r = client.post("/api/v1/leave/sick", headers=inst, json={"lesson_id": l["id"], "reason": "Learner called: unwell"})
    assert r.status_code == 201 and r.json()["method"] == "VIA_INSTRUCTOR"
    other = lesson(client, staff, world, world["e2"], instructor="i2", vehicle="c2", hh=11)
    assert client.post("/api/v1/leave/sick", headers=inst, json={"lesson_id": other["id"], "reason": "x y z"}).status_code == 403


def test_first_accept_wins_and_others_are_withdrawn(client, staff, db, world):
    l = lesson(client, staff, world, world["e1"])
    learners = extra_students(db, world, 2)
    for s, e in learners:
        db.add(m.SlotRecoveryEntry(student_id=s.id, enrollment_id=e.id, source=QueueSource.WAITLIST, priority=3))
    db.commit()
    stu = login(client, RoleName.STUDENT)
    r = client.post("/api/v1/lessons/%d/cancel" % l["id"], headers=stu, json={"reason": "Exam clash"})
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
    offers = client.get("/api/v1/leave/offers", headers=staff).json()
    assert len(offers) == 2 and {o["status"] for o in offers} == {"OPEN"}
    a, b = offers
    r = client.post(f"/api/v1/leave/offers/{a['id']}/accept", headers=staff)
    assert r.status_code == 200 and r.json()["status"] == "ACCEPTED" and r.json()["lesson_id"]
    r = client.post(f"/api/v1/leave/offers/{b['id']}/accept", headers=staff)
    assert r.status_code == 409
    statuses = {o["id"]: o["status"] for o in client.get("/api/v1/leave/offers", headers=staff).json()}
    assert statuses[b["id"]] == "WITHDRAWN"
    db.expire_all()
    entry_b = db.get(m.SlotRecoveryEntry, b["queue_entry_id"])
    assert entry_b.status == QueueStatus.WAITING
    booked = db.get(m.Lesson, db.get(m.SlotOffer, a["id"]).lesson_id)
    assert booked.allocation_source.value == "RECOVERY"


def test_decline_reoffers_to_next_learner(client, staff, db, world):
    from app.core import rules
    l = lesson(client, staff, world, world["e1"])
    learners = extra_students(db, world, 2)
    for s, e in learners:
        db.add(m.SlotRecoveryEntry(student_id=s.id, enrollment_id=e.id, source=QueueSource.WAITLIST, priority=3))
        db.commit()
    db.add(m.AppSetting(key="offer_candidates", value=1))
    db.commit()
    rules.invalidate()
    client.post("/api/v1/lessons/%d/cancel" % l["id"], headers=staff, json={"reason": "Learner travelling"})
    first = client.get("/api/v1/leave/offers", headers=staff).json()
    assert len(first) == 1 and first[0]["student_id"] == learners[0][0].id
    client.post(f"/api/v1/leave/offers/{first[0]['id']}/decline", headers=staff)
    offers = client.get("/api/v1/leave/offers?open_only=true", headers=staff).json()
    assert len(offers) == 1 and offers[0]["student_id"] == learners[1][0].id


def test_instructor_leave_blocks_booking_and_creates_substitution(client, staff, world):
    l = lesson(client, staff, world, world["e1"], days=3, hh=9)
    inst = login(client, RoleName.INSTRUCTOR)
    d = (date.today() + timedelta(days=3)).isoformat()
    r = client.post("/api/v1/leave/instructor", headers=inst, json={"start_date": d, "end_date": d, "reason": "Medical appointment"})
    assert r.status_code == 201 and r.json()["lessons_still_assigned"] == 1
    r = client.post(f"/api/v1/leave/instructor/{r.json()['id']}/decide", headers=staff, json={"approve": True})
    assert r.status_code == 200 and r.json()["proposal_id"]
    p = [x for x in client.get("/api/v1/substitution/proposals", headers=staff).json() if x["id"] == r.json()["proposal_id"]][0]
    assert p["changes"] and p["changes"][0]["to"]["instructor_id"] == world["i2"].id
    # new bookings with the instructor on leave are refused
    r2 = client.post("/api/v1/lessons", headers=staff, json={"enrollment_id": world["e2"].id, "instructor_id": world["i1"].id,
                                                             "vehicle_id": world["c2"].id, "start_at": future_slot(3, 14)})
    assert r2.status_code == 409 and "approved leave" in r2.text
    assert client.post(f"/api/v1/substitution/proposals/{p['id']}/apply", headers=staff).status_code == 200
    assert client.get(f"/api/v1/lessons/{l['id']}", headers=staff).json()["lesson"]["instructor_id"] == world["i2"].id


def test_school_fault_cancellation_queues_at_priority_two(client, staff, world):
    l = lesson(client, staff, world, world["e1"])
    r = client.post(f"/api/v1/lessons/{l['id']}/cancel", headers=staff, json={"reason": "Vehicle unavailable", "school_fault": True})
    assert r.status_code == 200 and r.json()["cancel_category"] == "SCHOOL"
    q = [x for x in client.get("/api/v1/leave/queue", headers=staff).json() if x["student_id"] == world["st"].id]
    assert q and q[0]["priority"] == 2
    stu = login(client, RoleName.STUDENT)
    assert client.post(f"/api/v1/lessons/{l['id']}/cancel", headers=stu, json={"reason": "x y z", "school_fault": True}).status_code in (403, 409)
