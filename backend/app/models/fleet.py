"""Vehicles, adaptations, live locations, health, maintenance, fines."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, pg_enum
from app.models.enums import AdaptationType, FleetStatus, HealthStatus, LocationSource, MaintenanceKind, VehicleType


class Vehicle(TimestampMixin, Base):
    __tablename__ = "vehicles"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)  # e.g. FG-C01
    registration_no: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    vehicle_type: Mapped[VehicleType] = mapped_column(pg_enum(VehicleType), nullable=False, index=True)
    make_model: Mapped[str] = mapped_column(String(80), nullable=False)
    transmission: Mapped[str] = mapped_column(String(16), default="MANUAL", nullable=False)
    dual_control: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fuel_type: Mapped[str] = mapped_column(String(16), default="PETROL", nullable=False)
    odometer_km: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fuel_level_pct: Mapped[int | None] = mapped_column(Integer)  # last reported by an inspection
    fleet_status: Mapped[FleetStatus] = mapped_column(pg_enum(FleetStatus), default=FleetStatus.AVAILABLE, nullable=False)
    health_status: Mapped[HealthStatus] = mapped_column(pg_enum(HealthStatus), default=HealthStatus.HEALTHY, nullable=False)
    health_score: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    last_service_on: Mapped[date | None] = mapped_column(Date)
    last_service_km: Mapped[int | None] = mapped_column(Integer)
    service_interval_km: Mapped[int] = mapped_column(Integer, default=5000, nullable=False)
    service_interval_days: Mapped[int] = mapped_column(Integer, default=180, nullable=False)
    insurance_expires_on: Mapped[date | None] = mapped_column(Date)
    puc_expires_on: Mapped[date | None] = mapped_column(Date)  # pollution certificate
    fitness_expires_on: Mapped[date | None] = mapped_column(Date)
    assigned_instructor_id: Mapped[int | None] = mapped_column(ForeignKey("instructors.id"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    adaptations: Mapped[list["VehicleAdaptation"]] = relationship(back_populates="vehicle", cascade="all, delete-orphan")


class VehicleAdaptation(TimestampMixin, Base):
    __tablename__ = "vehicle_adaptations"
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id", ondelete="CASCADE"), index=True, nullable=False)
    adaptation: Mapped[AdaptationType] = mapped_column(pg_enum(AdaptationType), nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_by: Mapped[str | None] = mapped_column(String(120))  # certifying professional / workshop
    verified_on: Mapped[date | None] = mapped_column(Date)
    vehicle: Mapped[Vehicle] = relationship(back_populates="adaptations")


class VehicleLocation(Base):
    __tablename__ = "vehicle_locations"
    __table_args__ = (Index("ix_vehicle_locations_vehicle_time", "vehicle_id", "recorded_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    speed_kmh: Mapped[float | None] = mapped_column(Float)
    heading_deg: Mapped[float | None] = mapped_column(Float)
    source: Mapped[LocationSource] = mapped_column(pg_enum(LocationSource), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class VehicleHealthSnapshot(Base):
    __tablename__ = "vehicle_health"
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id", ondelete="CASCADE"), index=True, nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[HealthStatus] = mapped_column(pg_enum(HealthStatus), nullable=False)
    breakdown: Mapped[dict] = mapped_column(JSON, nullable=False)  # each penalty + reason
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MaintenanceRecord(TimestampMixin, Base):
    __tablename__ = "maintenance_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id", ondelete="CASCADE"), index=True, nullable=False)
    kind: Mapped[MaintenanceKind] = mapped_column(pg_enum(MaintenanceKind), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    cost: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"), nullable=False)
    odometer_km: Mapped[int | None] = mapped_column(Integer)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class TrafficFine(TimestampMixin, Base):
    __tablename__ = "traffic_fines"
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), index=True, nullable=False)
    challan_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    offence: Mapped[str] = mapped_column(String(200), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Traced automatically by matching vehicle + time against lessons
    lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id"))
    instructor_id: Mapped[int | None] = mapped_column(ForeignKey("instructors.id"))
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"))
    is_paid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
