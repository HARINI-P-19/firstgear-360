"""Shared, database-driven analytics: operational alerts, instructor performance, required-document checks.
Every number is a SQL aggregate over live rows; nothing here is estimated or hardcoded."""
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.core import rules
from app.core.time import day_bounds, now_utc, today_local
from app.models import (Document, Enrollment, Instructor, InstructorLeaveRequest, Lesson, MaintenanceRecord, ReallocationProposal, SickLeaveRequest,
                        SkillAssessment, SlotRecoveryEntry, Student, TestResult, Vehicle, VehicleInspection)
from app.models.enums import (DocumentStatus, EnrollmentStatus, HealthStatus, InspectionResult, LeaveStatus, LessonStatus,
                              MaintenanceKind, QueueStatus, ReallocationStatus, TestOutcome, TestType)
from app.services import booking


def missing_documents(db: Session, student_id: int) -> list[str]:
    have = set(db.scalars(select(Document.doc_type).where(Document.student_id == student_id, Document.status != DocumentStatus.REJECTED)))
    return [d for d in rules.get("required_documents") if d not in have]


def licence_course_students(db: Session) -> list[tuple[Enrollment, Student]]:
    rows = db.scalars(select(Enrollment).where(Enrollment.status == EnrollmentStatus.ACTIVE)).all()
    return [(e, e.student) for e in rows if e.course.includes_licence]


def alerts(db: Session) -> list[dict]:
    today = today_local()
    soon = today + timedelta(days=30)
    out: list[dict] = []

    def add(severity: str, kind: str, title: str, detail: str, link: str, count: int = 1):
        out.append({"severity": severity, "kind": kind, "title": title, "detail": detail, "link": link, "count": count})

    pending_il = db.scalar(select(func.count()).select_from(InstructorLeaveRequest).where(InstructorLeaveRequest.status == LeaveStatus.PENDING))
    if pending_il:
        add("warning", "INSTRUCTOR_LEAVE", f"{pending_il} instructor leave request(s) to review", "Approve to generate substitutions",
            "/management/leave?tab=instructor", pending_il)
    away = db.scalars(select(InstructorLeaveRequest).where(InstructorLeaveRequest.status == LeaveStatus.APPROVED,
                                                           InstructorLeaveRequest.start_date <= today, InstructorLeaveRequest.end_date >= today)).all()
    if away:
        add("info", "INSTRUCTOR_ON_LEAVE", f"{len(away)} instructor(s) on leave today", ", ".join(sorted({db.get(Instructor, r.instructor_id).full_name for r in away})),
            "/management/leave?tab=instructor", len(away))
    sick = db.scalar(select(func.count()).select_from(SickLeaveRequest).where(SickLeaveRequest.status == LeaveStatus.PENDING))
    if sick:
        add("warning", "SICK_LEAVE", f"{sick} sick leave request(s) to review", "Approving releases the slot to the recovery queue",
            "/management/leave", sick)
    props = db.scalars(select(ReallocationProposal).where(ReallocationProposal.status == ReallocationStatus.PROPOSED)).all()
    unresolved = sum(len(p.unresolved) for p in props)
    if props:
        add("critical" if unresolved else "warning", "UNASSIGNED_LESSONS", f"{len(props)} substitution proposal(s) awaiting approval",
            f"{unresolved} lesson(s) have no alternative yet" if unresolved else "All affected lessons have a proposed substitute",
            "/management/leave?tab=substitution", len(props))
    waiting = db.scalar(select(func.count()).select_from(SlotRecoveryEntry).where(SlotRecoveryEntry.status.in_([QueueStatus.WAITING, QueueStatus.OFFERED])))
    if waiting:
        add("info", "RECOVERY_QUEUE", f"{waiting} learner(s) waiting for a replacement slot", "Sick-leave learners are offered slots first",
            "/management/leave?tab=queue", waiting)
    breakdowns = db.scalars(select(MaintenanceRecord).where(MaintenanceRecord.kind == MaintenanceKind.BREAKDOWN,
                                                            MaintenanceRecord.resolved.is_(False))).all()
    for m in breakdowns:
        add("critical", "VEHICLE_BREAKDOWN", f"{db.get(Vehicle, m.vehicle_id).code} breakdown unresolved", m.description[:120],
            "/management/maintenance")
    failed = db.scalars(select(VehicleInspection).where(VehicleInspection.result == InspectionResult.FAIL, VehicleInspection.cleared.is_(False))).all()
    for fi in failed:
        add("critical", "FAILED_INSPECTION", f"{db.get(Vehicle, fi.vehicle_id).code} failed inspection", "Blocked from allocation until cleared",
            "/management/maintenance?tab=inspections")
    for v in db.scalars(select(Vehicle).order_by(Vehicle.code)).unique():
        for label, kind, d in (("Insurance", "INSURANCE_EXPIRY", v.insurance_expires_on), ("PUC", "PUC_EXPIRY", v.puc_expires_on),
                               ("Fitness certificate", "FITNESS_EXPIRY", v.fitness_expires_on)):
            if d and d <= soon:
                expired = d < today
                add("critical" if expired else "warning", kind, f"{v.code} {label} {'expired' if expired else 'expires'} {d:%d %b %Y}",
                    v.registration_no, "/management/fleet")
        if v.health_status == HealthStatus.MAINTENANCE_DUE:
            add("warning", "MAINTENANCE_DUE", f"{v.code} maintenance due", f"Health score {v.health_score}", "/management/maintenance")
    ll_soon = db.scalars(select(Enrollment).where(Enrollment.status == EnrollmentStatus.ACTIVE, Enrollment.driving_licence_no.is_(None),
                                                  Enrollment.learner_licence_expires_on.is_not(None),
                                                  Enrollment.learner_licence_expires_on <= soon)).all()
    if ll_soon:
        add("warning", "LICENCE_DEADLINE", f"{len(ll_soon)} learner's licence(s) expire within 30 days",
            ", ".join(e.student.full_name for e in ll_soon[:4]) + ("…" if len(ll_soon) > 4 else ""), "/management/documents?tab=licences", len(ll_soon))
    missing = [(e, s) for e, s in licence_course_students(db) if missing_documents(db, s.id)]
    if missing:
        add("warning", "MISSING_DOCUMENTS", f"{len(missing)} licence learner(s) missing documents",
            ", ".join(s.full_name for _, s in missing[:4]) + ("…" if len(missing) > 4 else ""), "/management/documents?tab=missing", len(missing))
    dues = [(e, booking.amount_billed(e) - booking.amount_paid(db, e.id))
            for e in db.scalars(select(Enrollment).where(Enrollment.status == EnrollmentStatus.ACTIVE))]
    dues = [(e, d) for e, d in dues if d > 0]
    if dues:
        add("info", "PENDING_PAYMENTS", f"{len(dues)} learner(s) with a balance due",
            f"₹{sum((d for _, d in dues), Decimal('0')):,.0f} outstanding", "/management/finance", len(dues))
    order = {"critical": 0, "warning": 1, "info": 2}
    out.sort(key=lambda a: order[a["severity"]])
    return out


def instructor_performance(db: Session, instructor_id: int) -> dict:
    now = now_utc()
    d30, d90 = now - timedelta(days=30), now - timedelta(days=90)

    def count(*conds):
        return db.scalar(select(func.count()).select_from(Lesson).where(Lesson.instructor_id == instructor_id, *conds))

    completed_30 = count(Lesson.status == LessonStatus.COMPLETED, Lesson.start_at >= d30)
    completed_90 = count(Lesson.status == LessonStatus.COMPLETED, Lesson.start_at >= d90)
    no_show_90 = count(Lesson.status == LessonStatus.NO_SHOW, Lesson.start_at >= d90)
    upcoming_7 = count(Lesson.status == LessonStatus.SCHEDULED, Lesson.start_at >= now, Lesson.start_at < now + timedelta(days=7))
    t0, t1 = day_bounds(today_local())
    today = count(Lesson.status.in_([LessonStatus.SCHEDULED, LessonStatus.COMPLETED]), Lesson.start_at >= t0, Lesson.start_at < t1)
    students_90 = db.scalar(select(func.count(distinct(Lesson.student_id))).where(Lesson.instructor_id == instructor_id, Lesson.start_at >= d90))
    # skill gain on lessons this instructor taught: last minus first score per (learner, skill), averaged
    rows = db.execute(select(SkillAssessment.student_id, SkillAssessment.skill, SkillAssessment.score, SkillAssessment.assessed_at)
                      .join(Lesson, Lesson.id == SkillAssessment.lesson_id).where(Lesson.instructor_id == instructor_id)
                      .order_by(SkillAssessment.assessed_at)).all()
    series: dict[tuple, list[float]] = {}
    for sid, sk, sc, _ in rows:
        series.setdefault((sid, sk), []).append(sc)
    gains = [v[-1] - v[0] for v in series.values() if len(v) >= 2]
    taught = select(Lesson.student_id).where(Lesson.instructor_id == instructor_id, Lesson.status == LessonStatus.COMPLETED).distinct()
    first = db.execute(select(TestResult.outcome, func.count()).where(TestResult.student_id.in_(taught), TestResult.test_type == TestType.DRIVING,
                                                                      TestResult.attempt_no == 1, TestResult.outcome != TestOutcome.ABSENT)
                       .group_by(TestResult.outcome)).all()
    fd = {o.value: n for o, n in first}
    fa = sum(fd.values())
    return {"lessons_today": today, "completed_30d": completed_30, "completed_90d": completed_90, "upcoming_7d": upcoming_7,
            "no_show_rate_90d_pct": round(100 * no_show_90 / (completed_90 + no_show_90), 1) if completed_90 + no_show_90 else None,
            "students_90d": students_90, "avg_skill_gain": round(sum(gains) / len(gains), 1) if gains else None,
            "skill_gain_samples": len(gains),
            "first_attempt_pass_rate_pct": round(100 * fd.get("PASS", 0) / fa, 1) if fa else None, "first_attempts": fa,
            "notes": "Skill gain = latest minus first instructor score per learner and skill on this instructor's lessons. "
                     "Pass rate = official RTO first attempts of learners this instructor has taught (they may also have had other instructors)."}
