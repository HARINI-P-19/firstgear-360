"""Client (learner) portal. Every endpoint resolves the learner from the session, never from a URL parameter,
so a learner can only ever reach their own data."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import rules
from app.core.database import get_db
from app.core.deps import get_or_404, mask, require_roles, require_student
from app.core.time import now_utc, to_local, today_local
from app.models import (Course, Document, Enquiry, Enrollment, Instructor, LearnerSkill, Lesson, LessonFeedback, Notification,
                        NotificationRead, SkillAssessment, SlotOffer, SlotRecoveryEntry, TestBooking, TestResult, User, Vehicle,
                        VehicleLocation)
from app.models.enums import (AssessmentSource, DocumentStatus, EnquirySource, EnquiryStatus, EnrollmentStatus, LessonStatus,
                              OfferStatus, RoleName, SkillCode, TestBookingStatus)
from app.schemas.common import CourseOut, InstructorPublicOut, LessonOut, VehicleOut, display_status
from app.services import booking, licences, skills as skill_svc
from app.services.analytics_svc import missing_documents
from app.services.audit import audit, notify
from app.services.geo import haversine_m

router = APIRouter(prefix="/client", tags=["client portal"])
STUDENT = require_roles(RoleName.STUDENT)
PROMPT_SKILLS = [SkillCode.STEERING, SkillCode.CLUTCH_CONTROL, SkillCode.BRAKING, SkillCode.HILL_START, SkillCode.REVERSE_PARKING,
                 SkillCode.PARALLEL_PARKING, SkillCode.LANE_DISCIPLINE, SkillCode.TRAFFIC_AWARENESS, SkillCode.ROAD_SIGNS,
                 SkillCode.JUNCTION_HANDLING]


def _active_enrollment(db: Session, student_id: int) -> Enrollment | None:
    return db.scalar(select(Enrollment).where(Enrollment.student_id == student_id, Enrollment.status == EnrollmentStatus.ACTIVE)
                     .order_by(Enrollment.id.desc()).limit(1))


def _photo_id(db: Session, student_id: int) -> int | None:
    return db.scalar(select(Document.id).where(Document.student_id == student_id, Document.doc_type == "PHOTO",
                                               Document.status != DocumentStatus.REJECTED).order_by(Document.id.desc()).limit(1))


def _vehicle_card(db: Session, v: Vehicle, lesson: Lesson | None) -> dict:
    on = bool(lesson and lesson.start_at <= now_utc() <= lesson.end_at)
    return {"id": v.id, "code": v.code, "registration_no": v.registration_no, "make_model": v.make_model, "vehicle_type": v.vehicle_type.value,
            "transmission": v.transmission, "dual_control": v.dual_control, "status": display_status(v, on_lesson=on),
            "next_lesson_at": lesson.start_at if lesson else None}


@router.get("/overview")
def overview(db: Session = Depends(get_db), user: User = Depends(STUDENT)):
    me = require_student(db, user)
    e = _active_enrollment(db, me.id)
    now = now_utc()
    nxt = db.scalar(select(Lesson).where(Lesson.student_id == me.id, Lesson.status == LessonStatus.SCHEDULED, Lesson.end_at >= now)
                    .order_by(Lesson.start_at).limit(1))
    course = None
    if e:
        c = booking.lesson_countdown(db, e)
        total = c.included + c.extra_purchased
        billed, paid = booking.amount_billed(e), booking.amount_paid(db, e.id)
        course = {"enrollment_id": e.id, "course_name": e.course.name, "course_code": e.course.code, "vehicle_type": e.course.vehicle_type.value,
                  "lesson_minutes": e.course.lesson_minutes, "enrolled_on": e.enrolled_on, "lessons_total": total, "lessons_completed": c.completed,
                  "lessons_scheduled": c.scheduled, "lessons_remaining": c.remaining, "lessons_forfeited": c.late_cancelled,
                  "progress_pct": round(100 * c.completed / total) if total else 0, "balance_due": billed - paid,
                  "includes_licence": e.course.includes_licence}
    instr = db.get(Instructor, me.preferred_instructor_id) if me.preferred_instructor_id else (nxt.instructor if nxt else None)
    vehicle = _vehicle_card(db, nxt.vehicle, nxt) if nxt else None
    unread = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id, ~select(NotificationRead.id).where(NotificationRead.notification_id == Notification.id,
                                                                            NotificationRead.user_id == user.id).exists()))
    latest = db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(5)).all()
    reminders = []
    if nxt and nxt.start_at - now <= timedelta(hours=24):
        reminders.append({"kind": "UPCOMING_LESSON", "text": f"Lesson {to_local(nxt.start_at):%a %d %b at %H:%M} with {nxt.instructor.full_name}"})
    if course and course["balance_due"] > 0:
        reminders.append({"kind": "BALANCE_DUE", "text": f"₹{course['balance_due']:,.0f} balance due on your course"})
    if e and e.learner_licence_expires_on and not e.driving_licence_no:
        days = (e.learner_licence_expires_on - today_local()).days
        if days <= 30:
            reminders.append({"kind": "LICENCE", "text": "Your learner's licence has expired" if days < 0 else f"Learner's licence expires in {days} days"})
    if e and e.course.includes_licence:
        miss = missing_documents(db, me.id)
        if miss:
            reminders.append({"kind": "DOCUMENTS", "text": "Documents still needed: " + ", ".join(d.replace("_", " ").title() for d in miss)})
    open_offers = db.scalar(select(func.count()).select_from(SlotOffer).join(SlotRecoveryEntry, SlotRecoveryEntry.id == SlotOffer.queue_entry_id)
                            .where(SlotRecoveryEntry.student_id == me.id, SlotOffer.status == OfferStatus.OPEN, SlotOffer.expires_at > now))
    if open_offers:
        reminders.append({"kind": "SLOT_OFFER", "text": f"{open_offers} replacement slot offer(s) waiting for your answer"})
    return {"student": {"id": me.id, "student_code": f"FG-{me.id:05d}", "full_name": me.full_name, "phone": me.phone, "email": me.email,
                        "photo_document_id": _photo_id(db, me.id), "is_demo": me.is_demo},
            "course": course, "next_lesson": LessonOut.of(nxt).model_dump(mode="json") if nxt else None,
            "instructor": {**InstructorPublicOut.of(instr).model_dump(mode="json"),
                           "assigned": me.preferred_instructor_id == instr.id} if instr else None,
            "vehicle": vehicle, "unread_notifications": unread,
            "latest_notifications": [{"id": n.id, "title": n.title, "body": n.body, "created_at": n.created_at} for n in latest],
            "reminders": reminders}


@router.get("/progress")
def progress(db: Session = Depends(get_db), user: User = Depends(STUDENT)):
    """Instructor assessments per skill: previous, current, improvement, feedback and date. Internal scores only:
    official RTO results are shown separately under Documents & Licence."""
    me = require_student(db, user)
    current = {r.skill: r for r in db.scalars(select(LearnerSkill).where(LearnerSkill.student_id == me.id))}
    hist: dict[SkillCode, list[SkillAssessment]] = {}
    for a in db.scalars(select(SkillAssessment).where(SkillAssessment.student_id == me.id, SkillAssessment.source != AssessmentSource.RTO_DERIVED)
                        .order_by(SkillAssessment.assessed_at, SkillAssessment.id)):
        hist.setdefault(a.skill, []).append(a)
    skills = []
    for code in PROMPT_SKILLS + [k for k in hist if k not in PROMPT_SKILLS]:
        h = hist.get(code, [])
        last, prev = (h[-1] if h else None), (h[-2] if len(h) > 1 else None)
        skills.append({"skill": code.value, "assessed": bool(h), "current_score": current[code].score if code in current else None,
                       "latest_score": last.score if last else None, "previous_score": prev.score if prev else None,
                       "improvement": round(last.score - prev.score, 1) if last and prev else None,
                       "feedback": last.notes if last else None, "assessed_at": last.assessed_at if last else None,
                       "level": current[code].level if code in current else None, "assessments": len(h),
                       "history": [{"score": a.score, "assessed_at": a.assessed_at,
                                    "synthetic": a.source == AssessmentSource.SYNTHETIC_DEMO} for a in h[-12:]]})
    assessed = [s for s in skills if s["current_score"] is not None]
    w = {k.value: v for k, v in skill_svc.SKILL_WEIGHTS.items()}
    overall = round(sum(s["current_score"] * w[s["skill"]] for s in assessed) / sum(w[s["skill"]] for s in assessed), 1) if assessed else None
    weak = sorted([s for s in assessed if s["current_score"] < 60], key=lambda s: s["current_score"])[:4]
    fb = db.execute(select(LessonFeedback, Lesson).join(Lesson, Lesson.id == LessonFeedback.lesson_id).where(Lesson.student_id == me.id)
                    .order_by(Lesson.start_at.desc()).limit(10)).all()
    demo = any(x["synthetic"] for sk in skills for x in sk["history"])
    return {"overall_competency": overall, "assessed_skills": len(assessed), "includes_demo_data": demo,
            "method": "Overall = weighted average of current skill scores (instructor assessments, recent lessons weigh more).",
            "skills": skills, "needs_improvement": [{"skill": s["skill"], "score": s["current_score"]} for s in weak],
            "lesson_feedback": [{"lesson_id": l.id, "date": l.start_at, "instructor_name": l.instructor.full_name, "summary": f.summary,
                                 "observations": f.observations, "weaknesses": f.weaknesses, "recommended_practice": f.recommended_practice}
                                for f, l in fb]}


@router.get("/tracking")
def tracking(db: Session = Depends(get_db), user: User = Depends(STUDENT)):
    """Live position of the vehicle for the learner's lesson, only from 30 minutes before it starts until it ends.
    Positions recorded outside that window are never returned."""
    me = require_student(db, user)
    now = now_utc()
    l = db.scalar(select(Lesson).where(Lesson.student_id == me.id, Lesson.status == LessonStatus.SCHEDULED,
                                       Lesson.start_at <= now + timedelta(minutes=30), Lesson.end_at >= now).order_by(Lesson.start_at).limit(1))
    if l is None:
        return {"active": False, "message": "Tracking is available from 30 minutes before your lesson until it ends."}
    window_start = l.start_at - timedelta(minutes=30)
    loc = db.scalar(select(VehicleLocation).where(VehicleLocation.vehicle_id == l.vehicle_id, VehicleLocation.recorded_at >= window_start,
                                                  VehicleLocation.recorded_at <= now + timedelta(minutes=1))
                    .order_by(VehicleLocation.recorded_at.desc()).limit(1))
    stale_after = rules.get("location_stale_seconds")
    out = {"active": True, "lesson": LessonOut.of(l).model_dump(mode="json"), "vehicle": _vehicle_card(db, l.vehicle, l),
           "stale_after_seconds": stale_after, "location": None, "eta_minutes": None, "eta_note": None}
    if loc:
        age = int((now - loc.recorded_at).total_seconds())
        out["location"] = {"lat": loc.lat, "lng": loc.lng, "speed_kmh": loc.speed_kmh, "source": loc.source.value,
                           "simulated": loc.source.value != "GPS", "recorded_at": loc.recorded_at, "age_seconds": age, "stale": age > stale_after}
        # ETA only when it can be trusted: fresh signal, lesson not started, a pickup point to drive to
        if age <= stale_after and l.start_at > now and l.pickup_lat is not None:
            km = haversine_m(loc.lat, loc.lng, l.pickup_lat, l.pickup_lng) / 1000 * 1.3
            out["eta_minutes"] = max(1, round(km / 20 * 60))
            out["eta_note"] = "Estimate: straight-line distance x 1.3 at 20 km/h city speed"
    return out


@router.get("/licence")
def licence(db: Session = Depends(get_db), user: User = Depends(STUDENT)):
    me = require_student(db, user)
    e = _active_enrollment(db, me.id)
    tests = db.scalars(select(TestResult).where(TestResult.student_id == me.id).order_by(TestResult.test_date.desc())).all()
    bookings = db.scalars(select(TestBooking).where(TestBooking.student_id == me.id).order_by(TestBooking.scheduled_on.desc())).all()
    stage = None
    if e:
        if e.driving_licence_no:
            stage = "LICENSED"
        elif not e.learner_licence_issued_on:
            stage = "LL_PENDING" if e.course.includes_licence else None
        else:
            eligible = e.learner_licence_issued_on + timedelta(days=rules.get("ll_min_days_before_dl_test"))
            stage = "DL_TEST_ELIGIBLE" if today_local() >= eligible else "LL_ACTIVE"
    return {"enrollment_id": e.id if e else None, "course": e.course.name if e else None, "stage": stage,
            "learner_licence_no": e.learner_licence_no if e else None, "learner_licence_issued_on": e.learner_licence_issued_on if e else None,
            "learner_licence_expires_on": e.learner_licence_expires_on if e else None, "driving_licence_no": e.driving_licence_no if e else None,
            "dl_test_eligible_on": (e.learner_licence_issued_on + timedelta(days=rules.get("ll_min_days_before_dl_test")))
            if e and e.learner_licence_issued_on else None,
            "records": licences.records_for(db, me.id),
            "required_documents": rules.get("required_documents") if e and e.course.includes_licence else [],
            "missing_documents": missing_documents(db, me.id) if e and e.course.includes_licence else [],
            "test_bookings": [{"id": b.id, "test_type": b.test_type.value, "scheduled_on": b.scheduled_on, "slot_time": b.slot_time,
                               "rto_office": b.rto_office, "status": b.status.value} for b in bookings],
            "test_results": [{"id": t.id, "test_type": t.test_type.value, "attempt_no": t.attempt_no, "test_date": t.test_date,
                              "outcome": t.outcome.value, "rto_office": t.rto_office, "retest_eligible_on": t.retest_eligible_on,
                              "failure_reasons": [{"skill": f.skill.value, "severity": f.severity} for f in t.failure_reasons],
                              "source": "OFFICIAL_RTO"} for t in tests]}


@router.get("/courses")
def courses(db: Session = Depends(get_db), user: User = Depends(STUDENT)):
    me = require_student(db, user)
    from app.api.v1.students import enrollment_out
    mine = db.scalars(select(Enrollment).where(Enrollment.student_id == me.id).order_by(Enrollment.id.desc())).all()
    pending = db.scalars(select(Enquiry).where(Enquiry.phone == me.phone, Enquiry.status.in_([EnquiryStatus.NEW, EnquiryStatus.CONTACTED,
                                                                                               EnquiryStatus.FOLLOW_UP]))).all()
    return {"catalog": [CourseOut.model_validate(c) for c in db.scalars(select(Course).where(Course.is_active.is_(True)).order_by(Course.price))],
            "enrollments": [enrollment_out(db, e) for e in mine],
            "pending_requests": [{"id": q.id, "course_id": q.course_interest_id, "created_at": q.created_at, "status": q.status.value} for q in pending]}


class CourseRequestIn(BaseModel):
    course_id: int
    note: str | None = Field(default=None, max_length=300)


@router.post("/course-requests", status_code=201)
def request_course(body: CourseRequestIn, db: Session = Depends(get_db), user: User = Depends(STUDENT)):
    """Learners ask to enrol; the office confirms the enrolment and takes payment."""
    me = require_student(db, user)
    c = get_or_404(db, Course, body.course_id)
    if not c.is_active:
        raise HTTPException(422, "Course is not open for enrolment")
    if db.scalar(select(Enrollment.id).where(Enrollment.student_id == me.id, Enrollment.course_id == c.id, Enrollment.status == EnrollmentStatus.ACTIVE)):
        raise HTTPException(409, f"You are already enrolled in {c.name}")
    if db.scalar(select(Enquiry.id).where(Enquiry.phone == me.phone, Enquiry.status.in_([EnquiryStatus.NEW, EnquiryStatus.CONTACTED, EnquiryStatus.FOLLOW_UP]))):
        raise HTTPException(409, "You already have a request with the office; they will contact you")
    q = Enquiry(name=me.full_name, phone=me.phone, source=EnquirySource.WEBSITE, course_interest_id=c.id, status=EnquiryStatus.NEW,
                notes=f"Portal request from registered learner FG-{me.id:05d}" + (f": {body.note}" if body.note else ""), converted_student_id=me.id)
    db.add(q)
    db.flush()
    audit(db, user.id, "course.requested", "enquiry", q.id, course=c.code)
    for role in ("ADMIN", "STAFF"):
        notify(db, role=role, kind="COURSE_REQUEST", title="Course request from a learner", body=f"{me.full_name} asked to join {c.name}",
               entity_type="enquiry", entity_id=q.id)
    db.commit()
    return {"id": q.id, "course_id": c.id, "status": q.status.value}
