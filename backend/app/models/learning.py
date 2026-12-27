"""Lessons, attendance, feedback, skills, tests, accessibility, routes."""
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import ExcludeConstraint, TSTZRANGE
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, pg_enum
from app.models.enums import (
    AllocationSource, AssessmentSource, LessonStatus, ReallocationStatus, RouteRecStatus, SkillCode,
    SlopeCategory, TestOutcome, TestType, VerificationStatus,
)

# Only SCHEDULED/COMPLETED lessons occupy a resource; cancelled ones free it.
_ACTIVE = text("status IN ('SCHEDULED','COMPLETED')")


class Lesson(TimestampMixin, Base):
    __tablename__ = "lessons"
    __table_args__ = (
        CheckConstraint("end_at > start_at", name="ck_lesson_time_order"),
        # Database-level guarantee: no double-booking of an instructor or a vehicle.
        ExcludeConstraint(("instructor_id", "="), (func.tstzrange(text("start_at"), text("end_at")), "&&"),
                          name="ex_lesson_instructor_overlap", using="gist", where=_ACTIVE),
        ExcludeConstraint(("vehicle_id", "="), (func.tstzrange(text("start_at"), text("end_at")), "&&"),
                          name="ex_lesson_vehicle_overlap", using="gist", where=_ACTIVE),
        ExcludeConstraint(("student_id", "="), (func.tstzrange(text("start_at"), text("end_at")), "&&"),
                          name="ex_lesson_student_overlap", using="gist", where=_ACTIVE),
        Index("ix_lessons_start", "start_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    enrollment_id: Mapped[int] = mapped_column(ForeignKey("enrollments.id", ondelete="CASCADE"), index=True, nullable=False)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    instructor_id: Mapped[int] = mapped_column(ForeignKey("instructors.id"), nullable=False)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[LessonStatus] = mapped_column(pg_enum(LessonStatus), default=LessonStatus.SCHEDULED, nullable=False)
    is_extra: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pickup_lat: Mapped[float | None] = mapped_column(Float)
    pickup_lng: Mapped[float | None] = mapped_column(Float)
    allocation_source: Mapped[AllocationSource] = mapped_column(pg_enum(AllocationSource), default=AllocationSource.MANUAL, nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(String(200))
    cancel_category: Mapped[str | None] = mapped_column(String(16))  # STUDENT | SICK_LEAVE | SCHOOL
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    support_notes: Mapped[str | None] = mapped_column(Text)  # lesson-specific accessibility support

    instructor = relationship("Instructor", lazy="joined")
    vehicle = relationship("Vehicle", lazy="joined")
    student = relationship("Student", lazy="joined")

    @property
    def consumes_lesson(self) -> bool:
        return self.status in (LessonStatus.SCHEDULED, LessonStatus.COMPLETED, LessonStatus.LATE_CANCELLED, LessonStatus.NO_SHOW)


class LessonAttendance(Base):
    __tablename__ = "lesson_attendance"
    id: Mapped[int] = mapped_column(primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"), unique=True, nullable=False)
    attended: Mapped[bool] = mapped_column(Boolean, nullable=False)
    marked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    marked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    km_driven: Mapped[float | None] = mapped_column(Float)


class LessonFeedback(TimestampMixin, Base):
    __tablename__ = "lesson_feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"), unique=True, nullable=False)
    instructor_id: Mapped[int] = mapped_column(ForeignKey("instructors.id"), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    observations: Mapped[str | None] = mapped_column(Text)
    weaknesses: Mapped[str | None] = mapped_column(Text)
    recommended_practice: Mapped[str | None] = mapped_column(Text)
    route_recommendation_id: Mapped[int | None] = mapped_column(ForeignKey("route_recommendations.id"))


class LearnerSkill(Base):
    """Current competency snapshot per student per skill (history lives in skill_assessments)."""
    __tablename__ = "learner_skills"
    __table_args__ = (UniqueConstraint("student_id", "skill", name="uq_learner_skill"),
                      CheckConstraint("score BETWEEN 0 AND 100", name="ck_learner_skill_score"),
                      CheckConstraint("level BETWEEN 1 AND 4", name="ck_learner_skill_level"))
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True, nullable=False)
    skill: Mapped[SkillCode] = mapped_column(pg_enum(SkillCode), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)  # progression level 1-4
    level_approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    assessments_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class SkillAssessment(Base):
    """Append-only competency history. Never updated, never overwritten."""
    __tablename__ = "skill_assessments"
    __table_args__ = (CheckConstraint("score BETWEEN 0 AND 100", name="ck_assessment_score"),
                      Index("ix_skill_assess_student_skill", "student_id", "skill", "assessed_at"))
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id", ondelete="SET NULL"))
    assessor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    skill: Mapped[SkillCode] = mapped_column(pg_enum(SkillCode), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[AssessmentSource] = mapped_column(pg_enum(AssessmentSource), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class TestResult(TimestampMixin, Base):
    """Official RTO result only. Internal assessments live in skill_assessments."""
    __tablename__ = "test_results"
    __table_args__ = (UniqueConstraint("student_id", "test_type", "attempt_no", name="uq_test_attempt"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True, nullable=False)
    enrollment_id: Mapped[int | None] = mapped_column(ForeignKey("enrollments.id", ondelete="SET NULL"))
    test_type: Mapped[TestType] = mapped_column(pg_enum(TestType), nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    test_date: Mapped[date] = mapped_column(Date, nullable=False)
    outcome: Mapped[TestOutcome] = mapped_column(pg_enum(TestOutcome), nullable=False)
    rto_office: Mapped[str | None] = mapped_column(String(80))
    examiner_remarks: Mapped[str | None] = mapped_column(Text)
    retest_eligible_on: Mapped[date | None] = mapped_column(Date)
    retest_scheduled_on: Mapped[date | None] = mapped_column(Date)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    failure_reasons: Mapped[list["TestFailureReason"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class TestFailureReason(Base):
    __tablename__ = "test_failure_reasons"
    id: Mapped[int] = mapped_column(primary_key=True)
    test_result_id: Mapped[int] = mapped_column(ForeignKey("test_results.id", ondelete="CASCADE"), index=True, nullable=False)
    skill: Mapped[SkillCode] = mapped_column(pg_enum(SkillCode), nullable=False)
    severity: Mapped[int] = mapped_column(Integer, default=2, nullable=False)  # 1 minor .. 3 critical
    description: Mapped[str | None] = mapped_column(Text)


class AccessibilityProfile(TimestampMixin, Base):
    """Sensitive. Voluntary, consent-based, readable only by admin, assigned instructor and the student."""
    __tablename__ = "accessibility_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), unique=True, nullable=False)
    consent_given: Mapped[bool] = mapped_column(Boolean, nullable=False)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    required_adaptations: Mapped[list] = mapped_column(JSON, nullable=False)  # list[AdaptationType], set by verifier
    requires_accessibility_certified_instructor: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    visual_instructions: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    written_instructions: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)  # minimal, need-to-know only
    status: Mapped[VerificationStatus] = mapped_column(pg_enum(VerificationStatus), default=VerificationStatus.PENDING, nullable=False)
    verified_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    verifier_name: Mapped[str | None] = mapped_column(String(120))  # qualified professional
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    requirements: Mapped[list["AccessibilityRequirement"]] = relationship(  # noqa: F821
        "AccessibilityRequirement", cascade="all, delete-orphan", lazy="selectin", order_by="AccessibilityRequirement.need")

    @property
    def needs(self) -> list[str]:
        return [r.need.value for r in self.requirements]


class RouteSegment(TimestampMixin, Base):
    __tablename__ = "route_segments"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    path: Mapped[list] = mapped_column(JSON, nullable=False)  # [[lat,lng], ...] polyline
    start_lat: Mapped[float] = mapped_column(Float, nullable=False)
    start_lng: Mapped[float] = mapped_column(Float, nullable=False)
    length_m: Mapped[float] = mapped_column(Float, nullable=False)
    road_type: Mapped[str] = mapped_column(String(32), nullable=False)  # RESIDENTIAL, ARTERIAL, GROUND, ...
    slope: Mapped[SlopeCategory] = mapped_column(pg_enum(SlopeCategory), nullable=False)
    traffic_complexity: Mapped[int] = mapped_column(Integer, nullable=False)  # 1..5
    junction_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    parking_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    road_width_m: Mapped[float] = mapped_column(Float, nullable=False)
    road_condition: Mapped[str] = mapped_column(String(16), default="GOOD", nullable=False)
    exposure: Mapped[dict] = mapped_column(JSON, nullable=False)  # {SkillCode: 0..1}
    safety_risk: Mapped[float] = mapped_column(Float, nullable=False)  # 0..1
    min_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    allowed_vehicle_types: Mapped[list] = mapped_column(JSON, nullable=False)
    verification_status: Mapped[VerificationStatus] = mapped_column(pg_enum(VerificationStatus), default=VerificationStatus.PENDING, nullable=False)
    verified_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class RouteRecommendation(TimestampMixin, Base):
    __tablename__ = "route_recommendations"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True, nullable=False)
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    segment_ids: Mapped[list] = mapped_column(JSON, nullable=False)
    total_score: Mapped[float] = mapped_column(Float, nullable=False)
    total_length_m: Mapped[float] = mapped_column(Float, nullable=False)
    est_minutes: Mapped[float] = mapped_column(Float, nullable=False)
    explanation: Mapped[dict] = mapped_column(JSON, nullable=False)
    skill_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[RouteRecStatus] = mapped_column(pg_enum(RouteRecStatus), default=RouteRecStatus.PROPOSED, nullable=False)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReallocationProposal(TimestampMixin, Base):
    """Breakdown/unavailability handling: proposals are reviewed before bookings change."""
    __tablename__ = "reallocation_proposals"
    id: Mapped[int] = mapped_column(primary_key=True)
    trigger: Mapped[str] = mapped_column(String(200), nullable=False)
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id"))
    instructor_id: Mapped[int | None] = mapped_column(ForeignKey("instructors.id"))
    changes: Mapped[list] = mapped_column(JSON, nullable=False)  # [{lesson_id, from, to, reason}]
    unresolved: Mapped[list] = mapped_column(JSON, nullable=False)
    status: Mapped[ReallocationStatus] = mapped_column(pg_enum(ReallocationStatus), default=ReallocationStatus.PROPOSED, nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
