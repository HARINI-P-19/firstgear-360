"""Leave and recovery, vehicle inspections, settings, security, finance, licences, accessibility records.

Added for the FIRSTGEAR 360 master specification. Every table keeps who did what and when, so the
audit trail survives even if an audit_logs row is never read.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (JSON, BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String,
                        Text, UniqueConstraint, func, text)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, pg_enum
from app.models.enums import (AccessibilityNeed, AdaptationCheck, ExpenseCategory, InspectionResult, LeaveStatus, LicenceType,
                              OfferStatus, PaymentMethod, QueueSource, QueueStatus, SickLeaveMethod, TestBookingStatus, TestType)


# ---------------------------------------------------------------- leave & recovery
class SickLeaveRequest(TimestampMixin, Base):
    """A learner's sick leave for one booked lesson. Method A: portal. Method B: instructor reports it."""
    __tablename__ = "sick_leave_requests"
    __table_args__ = (
        # one live request per lesson; rejected/cancelled ones may be followed by a new request
        Index("uq_sick_leave_open_per_lesson", "lesson_id", unique=True, postgresql_where=text("status IN ('PENDING','APPROVED')")),
        Index("ix_sick_leave_status", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True, nullable=False)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False)
    method: Mapped[SickLeaveMethod] = mapped_column(pg_enum(SickLeaveMethod), nullable=False)
    reported_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    details: Mapped[str | None] = mapped_column(Text)
    status: Mapped[LeaveStatus] = mapped_column(pg_enum(LeaveStatus), default=LeaveStatus.PENDING, nullable=False)
    charged: Mapped[bool | None] = mapped_column(Boolean)  # set on approval from the configured policy
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(300))


class InstructorLeaveRequest(TimestampMixin, Base):
    __tablename__ = "instructor_leave_requests"
    __table_args__ = (CheckConstraint("end_date >= start_date", name="ck_instructor_leave_dates"),
                      Index("ix_instructor_leave_window", "instructor_id", "start_date", "end_date"))
    id: Mapped[int] = mapped_column(primary_key=True)
    instructor_id: Mapped[int] = mapped_column(ForeignKey("instructors.id", ondelete="CASCADE"), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    details: Mapped[str | None] = mapped_column(Text)
    status: Mapped[LeaveStatus] = mapped_column(pg_enum(LeaveStatus), default=LeaveStatus.PENDING, nullable=False)
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(300))
    proposal_id: Mapped[int | None] = mapped_column(ForeignKey("reallocation_proposals.id"))


class SlotRecoveryEntry(TimestampMixin, Base):
    """Learners owed a lesson slot. Priority 1 sick leave, 2 school-side misses, 3 normal waiting list."""
    __tablename__ = "slot_recovery_queue"
    __table_args__ = (Index("ix_recovery_queue_order", "status", "priority", "created_at"),
                      CheckConstraint("priority BETWEEN 1 AND 3", name="ck_recovery_priority"))
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True, nullable=False)
    enrollment_id: Mapped[int] = mapped_column(ForeignKey("enrollments.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[QueueSource] = mapped_column(pg_enum(QueueSource), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False)
    sick_leave_id: Mapped[int | None] = mapped_column(ForeignKey("sick_leave_requests.id", ondelete="SET NULL"))
    missed_lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id", ondelete="SET NULL"))
    preferred_hours: Mapped[list | None] = mapped_column(JSON)  # e.g. [7, 8, 17]; null = any hour
    status: Mapped[QueueStatus] = mapped_column(pg_enum(QueueStatus), default=QueueStatus.WAITING, nullable=False)
    booked_lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id", ondelete="SET NULL"))
    booked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(String(300))


class SlotOffer(TimestampMixin, Base):
    """A released slot offered to queued learners. Offers for the same slot share `slot_group`; the first
    learner to accept books it, the others are withdrawn."""
    __tablename__ = "slot_offers"
    __table_args__ = (Index("ix_slot_offers_group", "slot_group"), Index("ix_slot_offers_entry", "queue_entry_id", "status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    slot_group: Mapped[str] = mapped_column(String(36), nullable=False)
    queue_entry_id: Mapped[int] = mapped_column(ForeignKey("slot_recovery_queue.id", ondelete="CASCADE"), nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    instructor_id: Mapped[int] = mapped_column(ForeignKey("instructors.id"), nullable=False)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), nullable=False)
    released_from_lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id", ondelete="SET NULL"))
    status: Mapped[OfferStatus] = mapped_column(pg_enum(OfferStatus), default=OfferStatus.OPEN, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id", ondelete="SET NULL"))  # booking made on accept
    sms_status: Mapped[str | None] = mapped_column(String(24))


# ---------------------------------------------------------------- vehicle inspections
class VehicleInspection(TimestampMixin, Base):
    """Instructor pre-use checklist. A FAIL blocks the vehicle from allocation until management clears it."""
    __tablename__ = "vehicle_inspections"
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id", ondelete="CASCADE"), index=True, nullable=False)
    inspector_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    items: Mapped[dict] = mapped_column(JSON, nullable=False)  # {TYRES: {"status": "OK|ATTENTION|FAIL", "note": "..."}}
    result: Mapped[InspectionResult] = mapped_column(pg_enum(InspectionResult), nullable=False)
    fuel_level_pct: Mapped[int | None] = mapped_column(Integer)
    odometer_km: Mapped[int | None] = mapped_column(Integer)
    remarks: Mapped[str | None] = mapped_column(Text)
    cleared: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cleared_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    clearance_note: Mapped[str | None] = mapped_column(String(300))
    photos: Mapped[list["InspectionPhoto"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class InspectionPhoto(Base):
    __tablename__ = "inspection_photos"
    id: Mapped[int] = mapped_column(primary_key=True)
    inspection_id: Mapped[int] = mapped_column(ForeignKey("vehicle_inspections.id", ondelete="CASCADE"), index=True, nullable=False)
    stored_name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# ---------------------------------------------------------------- settings & security
class AppSetting(Base):
    """Business rules editable by management at runtime. Env vars are the defaults."""
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict | list | str | int | float | bool] = mapped_column(JSON, nullable=False)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    __table_args__ = (Index("ix_login_attempts_email_time", "email", "attempted_at"), Index("ix_login_attempts_ip_time", "ip", "attempted_at"))
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    ip: Mapped[str] = mapped_column(String(64), nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class NotificationRead(Base):
    """Per-user read state, so a role-wide alert read by one admin stays unread for the others."""
    __tablename__ = "notification_reads"
    __table_args__ = (UniqueConstraint("notification_id", "user_id", name="uq_notification_read"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class InvoiceCounter(Base):
    """Gap-free invoice numbers per Indian financial year (April-March), allocated atomically."""
    __tablename__ = "invoice_counters"
    financial_year: Mapped[str] = mapped_column(String(9), primary_key=True)  # e.g. 2026-27
    last_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


# ---------------------------------------------------------------- finance
class Expense(TimestampMixin, Base):
    """Running costs other than maintenance work (which stays in maintenance_records.cost)."""
    __tablename__ = "expenses"
    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[ExpenseCategory] = mapped_column(pg_enum(ExpenseCategory), index=True, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    spent_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id", ondelete="SET NULL"), index=True)
    litres: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))  # fuel only
    odometer_km: Mapped[int | None] = mapped_column(Integer)
    reference: Mapped[str | None] = mapped_column(String(64))
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class Refund(TimestampMixin, Base):
    __tablename__ = "refunds"
    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id", ondelete="CASCADE"), index=True, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    method: Mapped[PaymentMethod] = mapped_column(pg_enum(PaymentMethod), nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(64))
    refunded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


# ---------------------------------------------------------------- licences & tests
class LicenceRecord(TimestampMixin, Base):
    """Registry of learner's and driving licences. The enrollment's licence columns mirror the latest record."""
    __tablename__ = "licence_records"
    __table_args__ = (UniqueConstraint("licence_type", "licence_no", name="uq_licence_number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True, nullable=False)
    enrollment_id: Mapped[int | None] = mapped_column(ForeignKey("enrollments.id", ondelete="SET NULL"))
    licence_type: Mapped[LicenceType] = mapped_column(pg_enum(LicenceType), nullable=False)
    licence_no: Mapped[str] = mapped_column(String(32), nullable=False)
    issued_on: Mapped[date | None] = mapped_column(Date)
    expires_on: Mapped[date | None] = mapped_column(Date)
    issuing_rto: Mapped[str | None] = mapped_column(String(80))
    verified_document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class TestBooking(TimestampMixin, Base):
    __tablename__ = "test_bookings"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True, nullable=False)
    enrollment_id: Mapped[int | None] = mapped_column(ForeignKey("enrollments.id", ondelete="SET NULL"))
    test_type: Mapped[TestType] = mapped_column(pg_enum(TestType), nullable=False)
    scheduled_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    slot_time: Mapped[str | None] = mapped_column(String(5))  # HH:MM as given by the RTO
    rto_office: Mapped[str | None] = mapped_column(String(80))
    application_no: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[TestBookingStatus] = mapped_column(pg_enum(TestBookingStatus), default=TestBookingStatus.BOOKED, nullable=False)
    test_result_id: Mapped[int | None] = mapped_column(ForeignKey("test_results.id", ondelete="SET NULL"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


# ---------------------------------------------------------------- accessibility
class AccessibilityRequirement(Base):
    """One row per support need in a learner's accessibility profile (normalised from the old JSON list)."""
    __tablename__ = "accessibility_requirements"
    __table_args__ = (UniqueConstraint("profile_id", "need", name="uq_accessibility_requirement"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("accessibility_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    need: Mapped[AccessibilityNeed] = mapped_column(pg_enum(AccessibilityNeed), nullable=False)
    details: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AccessibilityAssessment(TimestampMixin, Base):
    """A qualified professional's assessment record. It records recommendations only: never a fitness verdict."""
    __tablename__ = "accessibility_assessments"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True, nullable=False)
    assessor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    assessor_qualification: Mapped[str | None] = mapped_column(String(120))
    assessed_on: Mapped[date] = mapped_column(Date, nullable=False)
    recommended_adaptations: Mapped[list] = mapped_column(JSON, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class AdaptationInspection(TimestampMixin, Base):
    """Inspection / maintenance of fitted adaptive equipment. FAILED withdraws the adaptation's verification."""
    __tablename__ = "adaptation_inspections"
    id: Mapped[int] = mapped_column(primary_key=True)
    adaptation_id: Mapped[int] = mapped_column(ForeignKey("vehicle_adaptations.id", ondelete="CASCADE"), index=True, nullable=False)
    inspected_on: Mapped[date] = mapped_column(Date, nullable=False)
    inspector_name: Mapped[str] = mapped_column(String(120), nullable=False)
    result: Mapped[AdaptationCheck] = mapped_column(pg_enum(AdaptationCheck), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(500))
    next_due_on: Mapped[date | None] = mapped_column(Date)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
