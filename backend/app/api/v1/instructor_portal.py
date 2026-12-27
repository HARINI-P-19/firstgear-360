"""Instructor workspace. The instructor is resolved from the session; every list is limited to their own
lessons and the learners they teach."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_instructor, require_roles, taught_students_stmt, teaches
from app.core.time import day_bounds, now_utc, today_local
from app.models import (AccessibilityProfile, Enrollment, InstructorLeaveRequest, LearnerSkill, Lesson, LessonAttendance, Notification,
                        NotificationRead, SkillAssessment, Student, User, Vehicle, VehicleInspection)
from app.models.enums import AllocationSource, EnrollmentStatus, LeaveStatus, LessonStatus, RoleName, VerificationStatus
from app.schemas.common import LessonOut, VehicleOut
from app.services import analytics_svc, booking, vehicle_health

router = APIRouter(prefix="/instructor", tags=["instructor portal"])
INSTRUCTOR = require_roles(RoleName.INSTRUCTOR)


def _pending_assessments(db: Session, instructor_id: int) -> list[Lesson]:
    """Completed lessons in the last 14 days with no skill score recorded."""
    since = now_utc() - timedelta(days=14)
    scored = select(SkillAssessment.lesson_id).where(SkillAssessment.lesson_id.is_not(None))
    return list(db.scalars(select(Lesson).where(Lesson.instructor_id == instructor_id, Lesson.status == LessonStatus.COMPLETED,
                                                Lesson.start_at >= since, Lesson.id.not_in(scored)).order_by(Lesson.start_at.desc())))


def _due_for_closing(db: Session, instructor_id: int) -> list[Lesson]:
    """Lessons that have started but have no attendance yet."""
    return list(db.scalars(select(Lesson).where(Lesson.instructor_id == instructor_id, Lesson.status == LessonStatus.SCHEDULED,
                                                Lesson.start_at <= now_utc() + timedelta(minutes=15)).order_by(Lesson.start_at)))


@router.get("/overview")
def overview(db: Session = Depends(get_db), user: User = Depends(INSTRUCTOR)):
    me = require_instructor(db, user)
    t0, t1 = day_bounds(today_local())
    now = now_utc()
    today = db.scalars(select(Lesson).where(Lesson.instructor_id == me.id, Lesson.start_at >= t0, Lesson.start_at < t1,
                                            Lesson.status.in_([LessonStatus.SCHEDULED, LessonStatus.COMPLETED, LessonStatus.NO_SHOW]))
                       .order_by(Lesson.start_at)).all()
    upcoming = db.scalar(select(func.count()).select_from(Lesson).where(Lesson.instructor_id == me.id, Lesson.status == LessonStatus.SCHEDULED,
                                                                        Lesson.start_at >= now))
    completed = db.scalar(select(func.count()).select_from(Lesson).where(Lesson.instructor_id == me.id, Lesson.status == LessonStatus.COMPLETED))
    students = db.scalar(select(func.count()).select_from(taught_students_stmt(me.id).subquery()))
    vehicles = db.scalars(select(Vehicle).where(Vehicle.assigned_instructor_id == me.id).order_by(Vehicle.code)).unique().all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id, ~select(NotificationRead.id).where(NotificationRead.notification_id == Notification.id,
                                                                            NotificationRead.user_id == user.id).exists()))
    leave = db.scalars(select(InstructorLeaveRequest).where(InstructorLeaveRequest.instructor_id == me.id,
                                                            InstructorLeaveRequest.status.in_([LeaveStatus.PENDING, LeaveStatus.APPROVED]),
                                                            InstructorLeaveRequest.end_date >= today_local())
                       .order_by(InstructorLeaveRequest.start_date)).all()
    subs = db.scalar(select(func.count()).select_from(Lesson).where(Lesson.instructor_id == me.id, Lesson.status == LessonStatus.SCHEDULED,
                                                                    Lesson.allocation_source == AllocationSource.REALLOCATION, Lesson.start_at >= now))
    return {"instructor": {"id": me.id, "full_name": me.full_name, "shift_start": me.shift_start, "shift_end": me.shift_end,
                           "is_available": me.is_available, "is_demo": me.is_demo},
            "assigned_students": students, "lessons_today": [LessonOut.of(l).model_dump(mode="json") for l in today],
            "completed_lessons": completed, "upcoming_lessons": upcoming,
            "vehicles": [{**VehicleOut.of(v).model_dump(mode="json"), "health": vehicle_health.evaluate(db, v)["score"]} for v in vehicles],
            "pending_assessments": len(_pending_assessments(db, me.id)), "due_for_closing": len(_due_for_closing(db, me.id)),
            "unread_notifications": unread, "substitution_lessons": subs,
            "leave": [{"id": r.id, "start_date": r.start_date, "end_date": r.end_date, "status": r.status.value, "reason": r.reason} for r in leave]}


@router.get("/students")
def students(db: Session = Depends(get_db), user: User = Depends(INSTRUCTOR)):
    me = require_instructor(db, user)
    now = now_utc()
    out = []
    for s in db.scalars(select(Student).where(Student.id.in_(taught_students_stmt(me.id))).order_by(Student.full_name)):
        e = db.scalar(select(Enrollment).where(Enrollment.student_id == s.id, Enrollment.status == EnrollmentStatus.ACTIVE)
                      .order_by(Enrollment.id.desc()).limit(1))
        c = booking.lesson_countdown(db, e) if e else None
        nxt = db.scalar(select(Lesson).where(Lesson.student_id == s.id, Lesson.instructor_id == me.id, Lesson.status == LessonStatus.SCHEDULED,
                                             Lesson.start_at >= now).order_by(Lesson.start_at).limit(1))
        att = db.execute(select(LessonAttendance.attended, func.count()).join(Lesson, Lesson.id == LessonAttendance.lesson_id)
                         .where(Lesson.student_id == s.id).group_by(LessonAttendance.attended)).all()
        a = {bool(k): n for k, n in att}
        scores = [r.score for r in db.scalars(select(LearnerSkill).where(LearnerSkill.student_id == s.id))]
        prof = db.scalar(select(AccessibilityProfile).where(AccessibilityProfile.student_id == s.id,
                                                            AccessibilityProfile.status == VerificationStatus.VERIFIED))
        out.append({"id": s.id, "student_code": f"FG-{s.id:05d}", "full_name": s.full_name, "phone": s.phone,
                    "assigned_to_me": s.preferred_instructor_id == me.id, "course": e.course.name if e else None,
                    "lessons_completed": c.completed if c else 0, "lessons_remaining": c.remaining if c else 0,
                    "next_lesson": nxt.start_at if nxt else None, "avg_skill_score": round(sum(scores) / len(scores), 1) if scores else None,
                    "attended": a.get(True, 0), "missed": a.get(False, 0), "has_accessibility_support": prof is not None,
                    "is_demo": s.is_demo})
    return out


@router.get("/students/{student_id}")
def student_detail(student_id: int, db: Session = Depends(get_db), user: User = Depends(INSTRUCTOR)):
    me = require_instructor(db, user)
    if not teaches(db, me.id, student_id):
        raise HTTPException(403, "You can only access learners you teach")
    s = db.get(Student, student_id)
    from app.api.v1.students import enrollment_out
    from app.services import skills as skill_svc
    lessons = db.scalars(select(Lesson).where(Lesson.student_id == s.id, Lesson.instructor_id == me.id).order_by(Lesson.start_at.desc()).limit(50))
    prof = db.scalar(select(AccessibilityProfile).where(AccessibilityProfile.student_id == s.id, AccessibilityProfile.status == VerificationStatus.VERIFIED))
    from app.api.v1.accessibility import out as acc_out
    return {"student": {"id": s.id, "student_code": f"FG-{s.id:05d}", "full_name": s.full_name, "phone": s.phone,
                        "pickup_address": s.address if s.needs_pickup else None, "needs_pickup": s.needs_pickup,
                        "assigned_to_me": s.preferred_instructor_id == me.id},
            "enrollments": [enrollment_out(db, e) for e in s.enrollments if e.status == EnrollmentStatus.ACTIVE],
            "skills": list(skill_svc.profile(db, s.id).values()),
            "lessons": [LessonOut.of(l).model_dump(mode="json") for l in lessons],
            "accessibility": acc_out(prof, for_instructor=True) if prof else None}


@router.get("/vehicles")
def my_vehicles(db: Session = Depends(get_db), user: User = Depends(INSTRUCTOR)):
    """Vehicles assigned to me plus any vehicle in my lessons over the next 7 days, with today's usage and condition."""
    me = require_instructor(db, user)
    now = now_utc()
    upcoming = db.scalars(select(Lesson).where(Lesson.instructor_id == me.id, Lesson.status == LessonStatus.SCHEDULED,
                                               Lesson.start_at >= now - timedelta(hours=2), Lesson.start_at < now + timedelta(days=7))
                          .order_by(Lesson.start_at)).all()
    ids = {v.id for v in db.scalars(select(Vehicle).where(Vehicle.assigned_instructor_id == me.id)).unique()} | {l.vehicle_id for l in upcoming}
    t0, t1 = day_bounds(today_local())
    out = []
    for v in db.scalars(select(Vehicle).where(Vehicle.id.in_(ids or {-1})).order_by(Vehicle.code)).unique():
        h = vehicle_health.evaluate(db, v)
        today_use = db.scalars(select(Lesson).where(Lesson.vehicle_id == v.id, Lesson.start_at >= t0, Lesson.start_at < t1,
                                                    Lesson.status.in_([LessonStatus.SCHEDULED, LessonStatus.COMPLETED])).order_by(Lesson.start_at)).all()
        last_insp = db.scalar(select(VehicleInspection).where(VehicleInspection.vehicle_id == v.id).order_by(VehicleInspection.id.desc()).limit(1))
        next_service_km = (v.last_service_km or 0) + v.service_interval_km
        out.append({"vehicle": VehicleOut.of(v).model_dump(mode="json"), "assigned_to_me": v.assigned_instructor_id == me.id,
                    "health": h, "operational_issues": booking.vehicle_operational(db, v),
                    "today": [{"start_at": l.start_at, "end_at": l.end_at, "student_name": l.student.full_name, "mine": l.instructor_id == me.id}
                              for l in today_use],
                    "my_upcoming": [{"lesson_id": l.id, "start_at": l.start_at, "student_name": l.student.full_name}
                                    for l in upcoming if l.vehicle_id == v.id][:10],
                    "maintenance": {"last_service_on": v.last_service_on, "next_service_km": next_service_km,
                                    "km_to_service": next_service_km - v.odometer_km},
                    "last_inspection": {"id": last_insp.id, "result": last_insp.result.value, "at": last_insp.created_at,
                                        "cleared": last_insp.cleared} if last_insp else None})
    return out


@router.get("/pending")
def pending(db: Session = Depends(get_db), user: User = Depends(INSTRUCTOR)):
    """Lessons waiting for me to close (attendance) or to score (assessment)."""
    me = require_instructor(db, user)
    return {"to_close": [LessonOut.of(l).model_dump(mode="json") for l in _due_for_closing(db, me.id)],
            "to_assess": [LessonOut.of(l).model_dump(mode="json") for l in _pending_assessments(db, me.id)]}


@router.get("/performance")
def performance(db: Session = Depends(get_db), user: User = Depends(INSTRUCTOR)):
    return analytics_svc.instructor_performance(db, require_instructor(db, user).id)
