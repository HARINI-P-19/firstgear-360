"""Owner dashboard. Every number is a live SQL aggregate over the database. No hardcoded metrics."""
from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import OFFICE, require_roles
from app.core.time import local_tz, now_utc
from app.models import (Course, Enquiry, Enrollment, Instructor, Lesson, MaintenanceRecord, Payment, ReallocationProposal,
                        Student, TestResult, TrafficFine, User, Vehicle)
from app.models.enums import EnquiryStatus, EnrollmentStatus, LessonStatus, ReallocationStatus, TestOutcome, TestType
from app.services import booking

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    s = get_settings()
    tz = local_tz()
    today = datetime.now(tz).date()
    day0 = datetime.combine(today, datetime.min.time(), tz)
    month0 = day0.replace(day=1)
    since = (month0 - timedelta(days=150)).replace(day=1)

    month_col = func.to_char(func.timezone(s.timezone, Payment.paid_at), "YYYY-MM")
    revenue_by_month = [{"month": m, "amount": float(a)} for m, a in db.execute(
        select(month_col, func.sum(Payment.amount)).where(Payment.paid_at >= since).group_by(month_col).order_by(month_col))]
    revenue_by_course = [{"course": c, "amount": float(a)} for c, a in db.execute(
        select(Course.name, func.sum(Payment.amount)).join(Enrollment, Enrollment.id == Payment.enrollment_id)
        .join(Course, Course.id == Enrollment.course_id).group_by(Course.name).order_by(func.sum(Payment.amount).desc()))]
    revenue_month = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.paid_at >= month0))

    outstanding = Decimal("0")
    for e in db.scalars(select(Enrollment).where(Enrollment.status == EnrollmentStatus.ACTIVE)):
        outstanding += booking.amount_billed(e) - booking.amount_paid(db, e.id)

    enq = db.execute(select(Enquiry.source, func.count(), func.sum(case((Enquiry.status == EnquiryStatus.CONVERTED, 1), else_=0)))
                     .group_by(Enquiry.source)).all()
    conversion = [{"source": src.value, "enquiries": n, "converted": int(c or 0), "rate": round(100 * (c or 0) / n, 1) if n else 0}
                  for src, n, c in enq]
    total_enq, total_conv = sum(r["enquiries"] for r in conversion), sum(r["converted"] for r in conversion)

    first = db.execute(select(TestResult.outcome, func.count()).where(TestResult.test_type == TestType.DRIVING, TestResult.attempt_no == 1,
                                                                      TestResult.outcome != TestOutcome.ABSENT).group_by(TestResult.outcome)).all()
    first_d = {o.value: n for o, n in first}
    fa_total = sum(first_d.values())

    lessons_today = db.execute(select(Lesson.status, func.count()).where(Lesson.start_at >= day0, Lesson.start_at < day0 + timedelta(days=1))
                               .group_by(Lesson.status)).all()
    vehicles = db.scalars(select(Vehicle)).unique().all()
    booked_min = db.scalar(select(func.coalesce(func.sum(func.extract("epoch", Lesson.end_at - Lesson.start_at) / 60), 0))
                           .where(Lesson.start_at >= day0, Lesson.start_at < day0 + timedelta(days=1),
                                  Lesson.status.in_([LessonStatus.SCHEDULED, LessonStatus.COMPLETED])))
    capacity_min = len(vehicles) * (s.close_hour - s.open_hour) * 60
    health_dist: dict[str, int] = {}
    fleet_dist: dict[str, int] = {}
    for v in vehicles:
        health_dist[v.health_status.value] = health_dist.get(v.health_status.value, 0) + 1
        fleet_dist[v.fleet_status.value] = fleet_dist.get(v.fleet_status.value, 0) + 1
    maint_cost = db.execute(select(MaintenanceRecord.kind, func.sum(MaintenanceRecord.cost))
                            .where(MaintenanceRecord.occurred_at >= since).group_by(MaintenanceRecord.kind)).all()

    instr_load = [{"instructor": n, "lessons": c} for n, c in db.execute(
        select(Instructor.full_name, func.count(Lesson.id)).join(Lesson, Lesson.instructor_id == Instructor.id)
        .where(Lesson.start_at >= day0 - timedelta(days=7), Lesson.status.in_([LessonStatus.SCHEDULED, LessonStatus.COMPLETED]))
        .group_by(Instructor.full_name).order_by(func.count(Lesson.id).desc()))]

    return {
        "generated_at": now_utc(),
        "kpis": {
            "active_students": db.scalar(select(func.count(func.distinct(Enrollment.student_id))).where(Enrollment.status == EnrollmentStatus.ACTIVE)),
            "new_students_this_month": db.scalar(select(func.count()).select_from(Student).where(Student.created_at >= month0)),
            "revenue_this_month": float(revenue_month),
            "outstanding_dues": float(outstanding),
            "lessons_today": sum(n for _, n in lessons_today),
            "fleet_utilization_today_pct": round(100 * float(booked_min) / capacity_min, 1) if capacity_min else 0,
            "enquiry_conversion_pct": round(100 * total_conv / total_enq, 1) if total_enq else None,
            "first_attempt_pass_rate_pct": round(100 * first_d.get("PASS", 0) / fa_total, 1) if fa_total else None,
            "open_reallocations": db.scalar(select(func.count()).select_from(ReallocationProposal).where(ReallocationProposal.status == ReallocationStatus.PROPOSED)),
            "unpaid_fines": db.scalar(select(func.count()).select_from(TrafficFine).where(TrafficFine.is_paid.is_(False))),
        },
        "revenue_by_month": revenue_by_month,
        "revenue_by_course": revenue_by_course,
        "enquiry_conversion": conversion,
        "first_attempt": {"pass": first_d.get("PASS", 0), "fail": first_d.get("FAIL", 0)},
        "lessons_today": {st.value: n for st, n in lessons_today},
        "fleet_status": fleet_dist,
        "vehicle_health": health_dist,
        "maintenance_cost": [{"kind": k.value, "amount": float(a or 0)} for k, a in maint_cost],
        "instructor_load_7d": instr_load,
    }
