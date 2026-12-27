"""Reports & analytics. Each report is a SQL aggregate over a date range, returned as JSON (columns + rows) or as
CSV with ?format=csv. Nothing is estimated or hardcoded; every report says how it is computed."""
import csv
import io
from collections import defaultdict
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core import rules
from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import OFFICE, require_roles
from app.core.time import local_tz, today_local
from app.models import (Course, Enquiry, Enrollment, Expense, Instructor, InstructorPayment, LearnerSkill, Lesson, LessonAttendance,
                        MaintenanceRecord, Payment, Refund, SickLeaveRequest, SlotOffer, SlotRecoveryEntry, Student, TestFailureReason,
                        TestResult, User, Vehicle)
from app.models.enums import (EnquiryStatus, LeaveStatus, LessonStatus, MaintenanceKind, OfferStatus, QueueSource, QueueStatus,
                              TestOutcome, TestType)

router = APIRouter(prefix="/reports", tags=["reports"])
ACTIVE = (LessonStatus.SCHEDULED, LessonStatus.COMPLETED)


def _bounds(d0: date, d1: date) -> tuple[datetime, datetime]:
    tz = local_tz()
    return datetime.combine(d0, datetime.min.time(), tz), datetime.combine(d1 + timedelta(days=1), datetime.min.time(), tz)


def _month(col):
    return func.to_char(func.timezone(get_settings().timezone, col), "YYYY-MM")


def r_enrollment(db, d0, d1, t0, t1):
    mo = _month(Enrollment.created_at)
    rows = db.execute(select(mo, Course.name, func.count()).join(Course, Course.id == Enrollment.course_id)
                      .where(Enrollment.created_at >= t0, Enrollment.created_at < t1).group_by(mo, Course.name).order_by(mo, Course.name)).all()
    return ["Month", "Course", "New enrollments"], [list(r) for r in rows], "Enrollments created per month and course."


def r_enquiry(db, d0, d1, t0, t1):
    rows = db.execute(select(Enquiry.source, func.count(), func.sum(case((Enquiry.status == EnquiryStatus.CONVERTED, 1), else_=0)))
                      .where(Enquiry.created_at >= t0, Enquiry.created_at < t1).group_by(Enquiry.source).order_by(func.count().desc())).all()
    out = [[s.value, n, int(c or 0), round(100 * (c or 0) / n, 1) if n else 0] for s, n, c in rows]
    return ["Source", "Enquiries", "Converted", "Conversion %"], out, "Enquiries received in the period and how many became students."


def r_workload(db, d0, d1, t0, t1):
    out = []
    for i in db.scalars(select(Instructor).order_by(Instructor.full_name)):
        st = dict(db.execute(select(Lesson.status, func.count()).where(Lesson.instructor_id == i.id, Lesson.start_at >= t0, Lesson.start_at < t1)
                             .group_by(Lesson.status)).all())
        mins = db.scalar(select(func.coalesce(func.sum(func.extract("epoch", Lesson.end_at - Lesson.start_at) / 60), 0))
                         .where(Lesson.instructor_id == i.id, Lesson.status == LessonStatus.COMPLETED, Lesson.start_at >= t0, Lesson.start_at < t1))
        out.append([i.full_name, st.get(LessonStatus.COMPLETED, 0), st.get(LessonStatus.SCHEDULED, 0), st.get(LessonStatus.NO_SHOW, 0),
                    st.get(LessonStatus.CANCELLED, 0) + st.get(LessonStatus.LATE_CANCELLED, 0), round(float(mins) / 60, 1)])
    return ["Instructor", "Completed", "Scheduled", "No-show", "Cancelled", "Hours taught"], out, "Lessons by instructor and outcome."


def r_utilization(db, d0, d1, t0, t1):
    days = (d1 - d0).days + 1
    capacity_h = days * (rules.get("close_hour") - rules.get("open_hour"))
    out = []
    for v in db.scalars(select(Vehicle).order_by(Vehicle.code)).unique():
        mins = db.scalar(select(func.coalesce(func.sum(func.extract("epoch", Lesson.end_at - Lesson.start_at) / 60), 0))
                         .where(Lesson.vehicle_id == v.id, Lesson.status.in_(ACTIVE), Lesson.start_at >= t0, Lesson.start_at < t1))
        km = db.scalar(select(func.coalesce(func.sum(LessonAttendance.km_driven), 0)).join(Lesson, Lesson.id == LessonAttendance.lesson_id)
                       .where(Lesson.vehicle_id == v.id, Lesson.start_at >= t0, Lesson.start_at < t1))
        h = float(mins) / 60
        out.append([v.code, v.registration_no, v.vehicle_type.value, round(h, 1), capacity_h, round(100 * h / capacity_h, 1) if capacity_h else 0,
                    round(float(km), 1)])
    return (["Vehicle", "Registration", "Type", "Booked hours", "Available hours", "Utilisation %", "Km on lessons"], out,
            f"Booked lesson hours against opening hours ({rules.get('open_hour'):02d}:00-{rules.get('close_hour'):02d}:00) for every day in the period.")


def r_maintenance(db, d0, d1, t0, t1):
    out = []
    for v in db.scalars(select(Vehicle).order_by(Vehicle.code)).unique():
        k = {kind: float(a or 0) for kind, a in db.execute(select(MaintenanceRecord.kind, func.sum(MaintenanceRecord.cost)).where(
            MaintenanceRecord.vehicle_id == v.id, MaintenanceRecord.occurred_at >= t0, MaintenanceRecord.occurred_at < t1).group_by(MaintenanceRecord.kind))}
        fuel_x = float(db.scalar(select(func.coalesce(func.sum(Expense.amount), 0)).where(Expense.vehicle_id == v.id, Expense.spent_on >= d0,
                                                                                          Expense.spent_on <= d1)) or 0)
        row = [v.code, k.get(MaintenanceKind.SERVICE, 0), k.get(MaintenanceKind.REPAIR, 0), k.get(MaintenanceKind.BREAKDOWN, 0),
               k.get(MaintenanceKind.FUEL, 0) + fuel_x, k.get(MaintenanceKind.INSPECTION, 0)]
        out.append(row + [round(sum(row[1:]), 2)])
    return (["Vehicle", "Service ₹", "Repair ₹", "Breakdown ₹", "Fuel ₹", "Inspection ₹", "Total ₹"], out,
            "Maintenance register costs plus vehicle-linked expenses (fuel) in the period.")


def r_tests(db, d0, d1, t0, t1):
    rows = db.execute(select(func.to_char(TestResult.test_date, "YYYY-MM"), TestResult.test_type, TestResult.outcome, TestResult.attempt_no)
                      .where(TestResult.test_date >= d0, TestResult.test_date <= d1)).all()
    agg = defaultdict(lambda: [0, 0, 0, 0, 0])
    for m, tt, oc, att in rows:
        a = agg[(m, tt.value)]
        a[0] += 1
        a[1] += oc == TestOutcome.PASS
        a[2] += oc == TestOutcome.FAIL
        if att == 1 and oc != TestOutcome.ABSENT:
            a[3] += 1
            a[4] += oc == TestOutcome.PASS
    out = [[m, t, a[0], a[1], a[2], round(100 * a[4] / a[3], 1) if a[3] else None] for (m, t), a in sorted(agg.items())]
    reasons = db.execute(select(TestFailureReason.skill, func.count()).join(TestResult, TestResult.id == TestFailureReason.test_result_id)
                         .where(TestResult.test_date >= d0, TestResult.test_date <= d1).group_by(TestFailureReason.skill)
                         .order_by(func.count().desc())).all()
    note = "Official RTO results only. Top failure reasons: " + (", ".join(f"{s.value.replace('_', ' ').lower()} ({n})" for s, n in reasons[:5]) or "none")
    return ["Month", "Test", "Taken", "Passed", "Failed", "First-attempt pass %"], out, note


def r_skills(db, d0, d1, t0, t1):
    rows = db.execute(select(LearnerSkill.skill, func.count(), func.avg(LearnerSkill.score),
                             func.sum(case((LearnerSkill.score < 60, 1), else_=0))).group_by(LearnerSkill.skill).order_by(func.avg(LearnerSkill.score))).all()
    out = [[s.value, n, round(float(a), 1), int(w or 0)] for s, n, a, w in rows]
    return (["Skill", "Learners assessed", "Average current score", "Learners below 60"], out,
            "Current internal competency per skill across all learners (instructor assessments, not RTO results).")


def r_revenue(db, d0, d1, t0, t1):
    data = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, 0.0])
    mp, mr, me, mm, mi = (_month(Payment.paid_at), _month(Refund.refunded_at), func.to_char(Expense.spent_on, "YYYY-MM"),
                          _month(MaintenanceRecord.occurred_at), _month(InstructorPayment.paid_at))
    for m, a in db.execute(select(mp, func.sum(Payment.amount)).where(Payment.paid_at >= t0, Payment.paid_at < t1).group_by(mp)):
        data[m][0] = float(a)
    for m, a in db.execute(select(mr, func.sum(Refund.amount)).where(Refund.refunded_at >= t0, Refund.refunded_at < t1).group_by(mr)):
        data[m][1] = float(a)
    for m, a in db.execute(select(me, func.sum(Expense.amount)).where(Expense.spent_on >= d0, Expense.spent_on <= d1).group_by(me)):
        data[m][2] = float(a)
    for m, a in db.execute(select(mm, func.sum(MaintenanceRecord.cost))
                           .where(MaintenanceRecord.occurred_at >= t0, MaintenanceRecord.occurred_at < t1).group_by(mm)):
        data[m][3] = float(a or 0)
    for m, a in db.execute(select(mi, func.sum(InstructorPayment.amount))
                           .where(InstructorPayment.paid_at >= t0, InstructorPayment.paid_at < t1).group_by(mi)):
        data[m][4] = float(a)
    out = [[m, *[round(x, 2) for x in v], round(v[0] - v[1] - v[2] - v[3] - v[4], 2)] for m, v in sorted(data.items())]
    return (["Month", "Income ₹", "Refunds ₹", "Expenses ₹", "Maintenance ₹", "Instructor pay ₹", "Result ₹"], out,
            "Cash basis per month: money received minus refunds, expenses, maintenance and instructor pay actually paid.")


def r_courses(db, d0, d1, t0, t1):
    out = []
    for c in db.scalars(select(Course).order_by(Course.id)):
        n = db.scalar(select(func.count()).select_from(Enrollment).where(Enrollment.course_id == c.id, Enrollment.created_at >= t0, Enrollment.created_at < t1))
        income = float(db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).join(Enrollment, Enrollment.id == Payment.enrollment_id)
                                 .where(Enrollment.course_id == c.id, Payment.paid_at >= t0, Payment.paid_at < t1)))
        pay = float(db.scalar(select(func.coalesce(func.sum(Instructor.per_lesson_pay), 0)).select_from(Lesson)
                              .join(Instructor, Instructor.id == Lesson.instructor_id).join(Enrollment, Enrollment.id == Lesson.enrollment_id)
                              .where(Enrollment.course_id == c.id, Lesson.status == LessonStatus.COMPLETED, Lesson.start_at >= t0, Lesson.start_at < t1)))
        out.append([c.name, n, round(income, 2), round(pay, 2), round(income - pay, 2)])
    return (["Course", "New enrollments", "Income ₹", "Instructor pay for its lessons ₹", "Contribution ₹"], out,
            "Contribution = income received for the course minus per-lesson instructor pay for its completed lessons, before fuel and overheads.")


def r_recovery(db, d0, d1, t0, t1):
    req = dict(db.execute(select(SickLeaveRequest.status, func.count()).where(SickLeaveRequest.created_at >= t0, SickLeaveRequest.created_at < t1)
                          .group_by(SickLeaveRequest.status)).all())
    entries = db.scalars(select(SlotRecoveryEntry).where(SlotRecoveryEntry.created_at >= t0, SlotRecoveryEntry.created_at < t1)).all()
    by_src = defaultdict(lambda: [0, 0, 0.0])
    for e in entries:
        b = by_src[e.source.value]
        b[0] += 1
        if e.status == QueueStatus.BOOKED and e.booked_at:
            b[1] += 1
            b[2] += (e.booked_at - e.created_at).total_seconds() / 86400
    offers = dict(db.execute(select(SlotOffer.status, func.count()).where(SlotOffer.created_at >= t0, SlotOffer.created_at < t1)
                             .group_by(SlotOffer.status)).all())
    out = [[src, n, rec, round(100 * rec / n, 1) if n else 0, round(days / rec, 1) if rec else None] for src, (n, rec, days) in sorted(by_src.items())]
    note = (f"Sick leave: {sum(req.values())} requests, {req.get(LeaveStatus.APPROVED, 0)} approved. Offers: {sum(offers.values())} made, "
            f"{offers.get(OfferStatus.ACCEPTED, 0)} accepted, {offers.get(OfferStatus.EXPIRED, 0)} expired, {offers.get(OfferStatus.DECLINED, 0)} declined.")
    return ["Queue source", "Learners queued", "Recovered (booked)", "Recovery %", "Average days to recover"], out, note


REPORTS = {
    "enrollment": ("Student enrollment", r_enrollment), "enquiry-conversion": ("Enquiry conversion", r_enquiry),
    "instructor-workload": ("Instructor workload", r_workload), "vehicle-utilization": ("Vehicle utilisation", r_utilization),
    "maintenance-expenditure": ("Maintenance expenditure", r_maintenance), "test-results": ("Driving test results", r_tests),
    "skill-performance": ("Student skill performance", r_skills), "revenue-expenses": ("Revenue and expenses", r_revenue),
    "course-profitability": ("Course profitability", r_courses), "recovery-efficiency": ("Sick leave recovery efficiency", r_recovery),
}


@router.get("")
def list_reports(_: User = Depends(require_roles(*OFFICE))):
    return [{"key": k, "title": t} for k, (t, _f) in REPORTS.items()]


@router.get("/{key}")
def run_report(key: str, date_from: date | None = None, date_to: date | None = None, format: str = "json",
               db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    if key not in REPORTS:
        raise HTTPException(404, "Unknown report")
    d1 = date_to or today_local()
    d0 = date_from or (d1 - timedelta(days=180)).replace(day=1)
    if d0 > d1:
        raise HTTPException(422, "Start date must be before end date")
    if (d1 - d0).days > 3 * 366:
        raise HTTPException(422, "Choose a period of at most three years")
    title, fn = REPORTS[key]
    t0, t1 = _bounds(d0, d1)
    columns, rows, note = fn(db, d0, d1, t0, t1)
    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([f"{title} ({d0} to {d1})"])
        w.writerow(columns)
        w.writerows(rows)
        w.writerow([])
        w.writerow([note])
        return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="firstgear-{key}-{d0}-{d1}.csv"'})
    return {"key": key, "title": title, "from": d0, "to": d1, "columns": columns, "rows": rows, "note": note}
