"""Users, roles, students, instructors, enquiries, courses, enrollments."""
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, Time, UniqueConstraint, Float, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, pg_enum
from app.models.enums import EnquirySource, EnquiryStatus, EnrollmentStatus, RoleName, VehicleType


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[RoleName] = mapped_column(pg_enum(RoleName), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(200))


class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # bumped on logout-everywhere / password change / deactivation: older tokens stop working
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    role: Mapped[Role] = relationship(lazy="joined")

    @property
    def role_name(self) -> RoleName:
        return self.role.name


class Course(TimestampMixin, Base):
    __tablename__ = "courses"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    vehicle_type: Mapped[VehicleType] = mapped_column(pg_enum(VehicleType), nullable=False)
    lesson_count: Mapped[int] = mapped_column(Integer, nullable=False)  # 0 = pay-per-lesson (refresher)
    lesson_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    per_lesson_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    includes_licence: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    duration_weeks: Mapped[int | None] = mapped_column(Integer)
    simulator_sessions: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    pickup_option: Mapped[str] = mapped_column(String(12), default="OPTIONAL", server_default="OPTIONAL", nullable=False)  # NONE | OPTIONAL | INCLUDED
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=0, server_default="0", nullable=False)


class Instructor(TimestampMixin, Base):
    __tablename__ = "instructors"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(15), nullable=False)
    licence_no: Mapped[str | None] = mapped_column(String(32), unique=True)
    experience_years: Mapped[int | None] = mapped_column(Integer)
    can_teach_car: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    can_teach_scooter: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    accessibility_certified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sign_language_basic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    shift_start: Mapped[time] = mapped_column(Time, nullable=False, default=time(6, 0))
    shift_end: Mapped[time] = mapped_column(Time, nullable=False, default=time(20, 0))
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    unavailable_reason: Mapped[str | None] = mapped_column(String(200))
    per_lesson_pay: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("150"), nullable=False)
    base_lat: Mapped[float | None] = mapped_column(Float)
    base_lng: Mapped[float | None] = mapped_column(Float)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Student(TimestampMixin, Base):
    __tablename__ = "students"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(15), index=True, nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    date_of_birth: Mapped[date] = mapped_column(Date, nullable=False)
    address: Mapped[str | None] = mapped_column(Text)
    pickup_lat: Mapped[float | None] = mapped_column(Float)
    pickup_lng: Mapped[float | None] = mapped_column(Float)
    needs_pickup: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    preferred_instructor_id: Mapped[int | None] = mapped_column(ForeignKey("instructors.id"))
    preferred_start_hour: Mapped[int | None] = mapped_column(Integer)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    preferred_instructor: Mapped[Instructor | None] = relationship()
    enrollments: Mapped[list["Enrollment"]] = relationship(back_populates="student", order_by="Enrollment.id")


class Enquiry(TimestampMixin, Base):
    __tablename__ = "enquiries"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(15), index=True, nullable=False)
    source: Mapped[EnquirySource] = mapped_column(pg_enum(EnquirySource), nullable=False)
    course_interest_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id"))
    status: Mapped[EnquiryStatus] = mapped_column(pg_enum(EnquiryStatus), default=EnquiryStatus.NEW, nullable=False, index=True)
    follow_up_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    converted_student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"))
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    course_interest: Mapped[Course | None] = relationship()


class Enrollment(TimestampMixin, Base):
    __tablename__ = "enrollments"
    __table_args__ = (UniqueConstraint("student_id", "course_id", "enrolled_on", name="uq_enrollment_once_per_day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True, nullable=False)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False)
    status: Mapped[EnrollmentStatus] = mapped_column(pg_enum(EnrollmentStatus), default=EnrollmentStatus.ACTIVE, nullable=False)
    enrolled_on: Mapped[date] = mapped_column(Date, server_default=func.current_date(), nullable=False)
    lessons_included: Mapped[int] = mapped_column(Integer, nullable=False)
    extra_lessons_purchased: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fee_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    # Licence tracking
    learner_licence_no: Mapped[str | None] = mapped_column(String(32))
    learner_licence_issued_on: Mapped[date | None] = mapped_column(Date)
    learner_licence_expires_on: Mapped[date | None] = mapped_column(Date)
    driving_licence_no: Mapped[str | None] = mapped_column(String(32))
    student: Mapped[Student] = relationship(back_populates="enrollments")
    course: Mapped[Course] = relationship(lazy="joined")


class InstructorPayment(TimestampMixin, Base):
    __tablename__ = "instructor_payments"
    __table_args__ = (UniqueConstraint("instructor_id", "period_start", name="uq_instructor_pay_period"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    instructor_id: Mapped[int] = mapped_column(ForeignKey("instructors.id"), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    lessons_count: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
