"""Booking rules shared by manual booking, the optimizer and reallocation.

Hard constraints (never relaxed):
  H1 working hours 06:00-20:00 local      H5 vehicle operational (fleet + health + no open breakdown)
  H2 no instructor overlap                 H6 instructor available and on shift
  H3 no vehicle overlap                    H7 verified accessibility arrangements when profile is verified
  H4 instructor qualified + vehicle type matches course
  H8 instructor not on approved leave that day   H9 no failed vehicle inspection awaiting clearance
H2/H3 (and student overlap) are additionally enforced by PostgreSQL exclusion constraints.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from datetime import date

from app.core import rules
from app.core.time import now_utc, to_local, within_working_hours
from app.models import (AccessibilityProfile, Course, Enrollment, Instructor, InstructorLeaveRequest, Lesson, MaintenanceRecord,
                        Payment, Refund, Student, Vehicle, VehicleInspection)
from app.models.enums import (BALANCE_PURPOSES, EnrollmentStatus, FleetStatus, HealthStatus, InspectionResult, LeaveStatus,
                              LessonStatus, MaintenanceKind, VehicleType, VerificationStatus)

ACTIVE_STATUSES = (LessonStatus.SCHEDULED, LessonStatus.COMPLETED)
CONSUMING_STATUSES = (LessonStatus.SCHEDULED, LessonStatus.COMPLETED, LessonStatus.LATE_CANCELLED, LessonStatus.NO_SHOW)
BLOCKING_FLEET = (FleetStatus.MAINTENANCE, FleetStatus.OFFLINE)
BLOCKING_HEALTH = (HealthStatus.UNSAFE, HealthStatus.UNDER_REPAIR)


# ---------- lesson countdown & billing ----------
@dataclass
class Countdown:
    included: int
    extra_purchased: int
    used: int
    remaining: int
    completed: int
    late_cancelled: int
    scheduled: int


def lesson_countdown(db: Session, enrollment: Enrollment) -> Countdown:
    rows = dict(db.execute(select(Lesson.status, func.count()).where(Lesson.enrollment_id == enrollment.id)
                           .group_by(Lesson.status)).all())
    used = sum(rows.get(s, 0) for s in CONSUMING_STATUSES)
    total = enrollment.lessons_included + enrollment.extra_lessons_purchased
    return Countdown(enrollment.lessons_included, enrollment.extra_lessons_purchased, used, max(total - used, 0),
                     rows.get(LessonStatus.COMPLETED, 0), rows.get(LessonStatus.LATE_CANCELLED, 0) + rows.get(LessonStatus.NO_SHOW, 0),
                     rows.get(LessonStatus.SCHEDULED, 0))


def extra_lesson_price(course: Course) -> Decimal:
    return course.per_lesson_price if course.per_lesson_price is not None else rules.get("extra_lesson_fee")


def amount_billed(enrollment: Enrollment) -> Decimal:
    return Decimal(enrollment.fee_total) + extra_lesson_price(enrollment.course) * enrollment.extra_lessons_purchased


def amount_paid(db: Session, enrollment_id: int) -> Decimal:
    """Payments that count against the course balance, net of refunds. Test and licence fees are separate."""
    paid = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(
        Payment.enrollment_id == enrollment_id, Payment.purpose.in_(BALANCE_PURPOSES)))
    refunded = db.scalar(select(func.coalesce(func.sum(Refund.amount), 0)).join(Payment, Payment.id == Refund.payment_id).where(
        Payment.enrollment_id == enrollment_id, Payment.purpose.in_(BALANCE_PURPOSES)))
    return Decimal(paid) - Decimal(refunded)


# ---------- hard-constraint checks ----------
def lesson_minutes(course: Course) -> int:
    return course.lesson_minutes


def open_breakdown(db: Session, vehicle_id: int) -> bool:
    return db.scalar(select(func.count()).select_from(MaintenanceRecord).where(
        MaintenanceRecord.vehicle_id == vehicle_id, MaintenanceRecord.kind == MaintenanceKind.BREAKDOWN,
        MaintenanceRecord.resolved.is_(False))) > 0


def failed_inspection(db: Session, vehicle_id: int) -> VehicleInspection | None:
    return db.scalar(select(VehicleInspection).where(VehicleInspection.vehicle_id == vehicle_id,
                                                     VehicleInspection.result == InspectionResult.FAIL,
                                                     VehicleInspection.cleared.is_(False)).order_by(VehicleInspection.id.desc()).limit(1))


def vehicle_operational(db: Session, v: Vehicle) -> list[str]:
    errs = []
    if failed_inspection(db, v.id):
        errs.append(f"Vehicle {v.code} failed an inspection and awaits management clearance")
    today = to_local(now_utc()).date()  # checked live: an expiry must block even before the nightly health refresh
    for label, d in (("insurance", v.insurance_expires_on), ("fitness certificate", v.fitness_expires_on)):
        if d is not None and d < today:
            errs.append(f"Vehicle {v.code} {label} expired on {d.isoformat()}")
    if v.fleet_status in BLOCKING_FLEET:
        errs.append(f"Vehicle {v.code} is {v.fleet_status.value}")
    if v.health_status in BLOCKING_HEALTH:
        errs.append(f"Vehicle {v.code} health is {v.health_status.value}")
    if open_breakdown(db, v.id):
        errs.append(f"Vehicle {v.code} has an unresolved breakdown")
    return errs


def instructor_qualified(i: Instructor, vt: VehicleType) -> bool:
    return i.can_teach_car if vt == VehicleType.CAR else i.can_teach_scooter


def verified_profile(db: Session, student_id: int) -> AccessibilityProfile | None:
    p = db.query(AccessibilityProfile).filter_by(student_id=student_id).one_or_none()
    return p if p and p.consent_given and p.status == VerificationStatus.VERIFIED else None


def vehicle_static_errors(db: Session, course: Course, profile: AccessibilityProfile | None, v: Vehicle,
                          check_vehicle: bool = True) -> list[str]:
    errs = []
    if v.vehicle_type != course.vehicle_type:
        errs.append(f"Vehicle {v.code} is a {v.vehicle_type.value}, course needs {course.vehicle_type.value}")
    if check_vehicle:
        errs += vehicle_operational(db, v)
    if profile is not None:
        have = {a.adaptation.value for a in v.adaptations if a.is_verified}
        missing = [a for a in profile.required_adaptations if a not in have]
        if missing:
            errs.append(f"Vehicle {v.code} lacks verified adaptations: {', '.join(missing)}")
    return errs


def leave_days(db: Session, lo: date, hi: date) -> dict[int, set[date]]:
    """Approved instructor leave between lo and hi (inclusive), as {instructor_id: {dates}}."""
    out: dict[int, set[date]] = {}
    for r in db.scalars(select(InstructorLeaveRequest).where(InstructorLeaveRequest.status == LeaveStatus.APPROVED,
                                                             InstructorLeaveRequest.start_date <= hi, InstructorLeaveRequest.end_date >= lo)):
        d = max(r.start_date, lo)
        while d <= min(r.end_date, hi):
            out.setdefault(r.instructor_id, set()).add(d)
            d += timedelta(days=1)
    return out


def instructor_static_errors(course: Course, profile: AccessibilityProfile | None, i: Instructor,
                             start: datetime, end: datetime, on_leave: set[date] | None = None) -> list[str]:
    errs = []
    if on_leave and to_local(start).date() in on_leave:
        errs.append(f"Instructor {i.full_name} is on approved leave that day")
    if not instructor_qualified(i, course.vehicle_type):
        errs.append(f"Instructor {i.full_name} is not qualified for {course.vehicle_type.value}")
    if not i.is_available:
        errs.append(f"Instructor {i.full_name} is unavailable ({i.unavailable_reason or 'no reason'})")
    ls, le = to_local(start), to_local(end)
    if ls.time() < i.shift_start or le.time() > i.shift_end or ls.date() != le.date():
        errs.append(f"Outside {i.full_name}'s shift {i.shift_start:%H:%M}-{i.shift_end:%H:%M}")
    if profile is not None and profile.requires_accessibility_certified_instructor and not i.accessibility_certified:
        errs.append(f"Instructor {i.full_name} is not accessibility-certified")
    return errs


def static_errors(db: Session, course: Course, profile: AccessibilityProfile | None, i: Instructor, v: Vehicle,
                  start: datetime, end: datetime, check_vehicle: bool = True, on_leave: set[date] | None = None) -> list[str]:
    """Checks that don't depend on other bookings (H1, H4-H9)."""
    errs = []
    if not within_working_hours(start, end):
        errs.append(f"Lesson must be within working hours ({rules.get('open_hour'):02d}:00-{rules.get('close_hour'):02d}:00)")
    errs += vehicle_static_errors(db, course, profile, v, check_vehicle)
    if on_leave is None:
        d = to_local(start).date()
        on_leave = leave_days(db, d, d).get(i.id, set())
    errs += instructor_static_errors(course, profile, i, start, end, on_leave)
    return errs


def overlap_errors(db: Session, *, instructor_id: int, vehicle_id: int, student_id: int, start: datetime, end: datetime,
                   exclude_ids: tuple[int, ...] = ()) -> list[str]:
    q = select(Lesson).where(Lesson.status.in_(ACTIVE_STATUSES), Lesson.start_at < end, Lesson.end_at > start,
                             or_(Lesson.instructor_id == instructor_id, Lesson.vehicle_id == vehicle_id, Lesson.student_id == student_id))
    if exclude_ids:
        q = q.where(Lesson.id.not_in(exclude_ids))
    errs = []
    for l in db.scalars(q):
        t = f"{to_local(l.start_at):%H:%M}-{to_local(l.end_at):%H:%M}"
        if l.instructor_id == instructor_id:
            errs.append(f"Instructor already booked {t} (lesson #{l.id})")
        if l.vehicle_id == vehicle_id:
            errs.append(f"Vehicle already booked {t} (lesson #{l.id})")
        if l.student_id == student_id:
            errs.append(f"Student already has a lesson {t} (lesson #{l.id})")
    return errs


def validate_booking(db: Session, enrollment: Enrollment, instructor: Instructor, vehicle: Vehicle, start: datetime,
                     exclude_ids: tuple[int, ...] = ()) -> tuple[datetime, list[str]]:
    end = start + timedelta(minutes=enrollment.course.lesson_minutes)
    errs = []
    if enrollment.status != EnrollmentStatus.ACTIVE:
        errs.append("Enrollment is not active")
    if start < now_utc() - timedelta(minutes=5):
        errs.append("Cannot book a lesson in the past")
    errs += static_errors(db, enrollment.course, verified_profile(db, enrollment.student_id), instructor, vehicle, start, end)
    errs += overlap_errors(db, instructor_id=instructor.id, vehicle_id=vehicle.id, student_id=enrollment.student_id,
                           start=start, end=end, exclude_ids=exclude_ids)
    return end, errs


def cancellation_outcome(lesson: Lesson, at: datetime | None = None) -> LessonStatus:
    """Cancellation under `late_cancel_hours` (default 3h) before start counts as a used lesson."""
    at = at or now_utc()
    return LessonStatus.LATE_CANCELLED if lesson.start_at - at < timedelta(hours=rules.get("late_cancel_hours")) else LessonStatus.CANCELLED


class BusyIndex:
    """In-memory view of active bookings in a time range, so the optimizer doesn't query per candidate."""

    def __init__(self, db: Session, start: datetime, end: datetime, exclude_ids: tuple[int, ...] = ()):
        q = select(Lesson).where(Lesson.status.in_(ACTIVE_STATUSES), Lesson.start_at < end, Lesson.end_at > start)
        if exclude_ids:
            q = q.where(Lesson.id.not_in(exclude_ids))
        self.busy: dict[tuple[str, int], list[tuple[datetime, datetime]]] = {}
        for l in db.scalars(q):
            for key in (("i", l.instructor_id), ("v", l.vehicle_id), ("s", l.student_id)):
                self.busy.setdefault(key, []).append((l.start_at, l.end_at))

    def free(self, kind: str, rid: int, start: datetime, end: datetime) -> bool:
        return all(not (s < end and e > start) for s, e in self.busy.get((kind, rid), ()))
