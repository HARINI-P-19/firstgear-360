import re
from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.models.enums import (AdaptationType, EnquirySource, EnquiryStatus, FleetStatus, HealthStatus, LessonStatus,
                              VehicleType)

PHONE_RE = re.compile(r"^[6-9]\d{9}$")
REG_RE = re.compile(r"^[A-Z]{2}\d{1,2}[A-Z]{0,3}\d{4}$")


def _phone(v: str) -> str:
    v = re.sub(r"[\s-]", "", v)
    if v.startswith("+91"):
        v = v[3:]
    if not PHONE_RE.match(v):
        raise ValueError("Enter a valid 10-digit Indian mobile number")
    return v


def _name(v: str) -> str:
    v = " ".join(v.split())
    if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{1,119}", v):
        raise ValueError("Name may contain letters, spaces, . ' - (2-120 chars)")
    return v


def _reg(v: str) -> str:
    v = re.sub(r"[\s-]", "", v.upper())
    if not REG_RE.match(v):
        raise ValueError("Registration must look like TN09AB1234")
    return v


Phone = Annotated[str, AfterValidator(_phone)]
PersonName = Annotated[str, AfterValidator(_name)]
RegNo = Annotated[str, AfterValidator(_reg)]
Lat = Annotated[float, Field(ge=-90, le=90)]
Lng = Annotated[float, Field(ge=-180, le=180)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CourseOut(ORM):
    id: int
    code: str
    name: str
    vehicle_type: VehicleType
    lesson_count: int
    lesson_minutes: int
    price: Decimal
    per_lesson_price: Decimal | None
    includes_licence: bool
    is_active: bool
    description: str | None = None
    duration_weeks: int | None = None
    simulator_sessions: int = 0
    pickup_option: str = "OPTIONAL"
    discount_percent: Decimal = Decimal("0")


class InstructorOut(ORM):
    """Management view: every field."""
    id: int
    user_id: int | None
    full_name: str
    phone: str
    licence_no: str | None
    experience_years: int | None = None
    can_teach_car: bool
    can_teach_scooter: bool
    accessibility_certified: bool
    sign_language_basic: bool
    shift_start: time
    shift_end: time
    is_available: bool
    unavailable_reason: str | None
    per_lesson_pay: Decimal
    is_demo: bool


class InstructorPublicOut(BaseModel):
    """What learners and other instructors may see: no pay, no login id, licence number masked."""
    id: int
    full_name: str
    phone: str | None
    licence_no_masked: str | None
    experience_years: int | None
    can_teach_car: bool
    can_teach_scooter: bool
    accessibility_certified: bool
    sign_language_basic: bool
    shift_start: time
    shift_end: time
    is_available: bool

    @classmethod
    def of(cls, i, show_phone: bool = True) -> "InstructorPublicOut":
        from app.core.deps import mask
        return cls(id=i.id, full_name=i.full_name, phone=i.phone if show_phone else None, licence_no_masked=mask(i.licence_no),
                   experience_years=i.experience_years, can_teach_car=i.can_teach_car, can_teach_scooter=i.can_teach_scooter,
                   accessibility_certified=i.accessibility_certified, sign_language_basic=i.sign_language_basic,
                   shift_start=i.shift_start, shift_end=i.shift_end, is_available=i.is_available)


class AdaptationOut(ORM):
    id: int
    adaptation: AdaptationType
    is_verified: bool
    verified_by: str | None
    verified_on: date | None


class VehicleOut(ORM):
    id: int
    code: str
    registration_no: str
    vehicle_type: VehicleType
    make_model: str
    transmission: str
    dual_control: bool
    fuel_type: str
    odometer_km: int
    fuel_level_pct: int | None = None
    fleet_status: FleetStatus
    health_status: HealthStatus
    health_score: int
    display_status: str | None = None
    last_service_on: date | None
    last_service_km: int | None
    service_interval_km: int
    insurance_expires_on: date | None
    puc_expires_on: date | None
    fitness_expires_on: date | None
    assigned_instructor_id: int | None
    is_demo: bool
    adaptations: list[AdaptationOut] = []

    @classmethod
    def of(cls, v, on_lesson: bool = False, assigned: bool = False) -> "VehicleOut":
        o = cls.model_validate(v)
        o.display_status = display_status(v, on_lesson, assigned)
        return o


def display_status(v, on_lesson: bool = False, assigned: bool = False) -> str:
    """One status for people, from the two stored axes. Safety first: a health problem always wins."""
    h, f = v.health_status.value, v.fleet_status.value
    if h in ("UNDER_REPAIR", "UNSAFE"):
        return h
    if f == "OFFLINE":
        return "OFFLINE"
    if f == "MAINTENANCE":
        return "UNDER_REPAIR"
    if on_lesson:
        return "ON_LESSON"
    if h in ("MAINTENANCE_DUE", "INSPECTION_REQUIRED"):
        return h
    if assigned or f == "ASSIGNED":
        return "ASSIGNED"
    if f in ("ON_LESSON", "RETURNING"):
        return f
    return "AVAILABLE"


class StudentOut(ORM):
    id: int
    user_id: int | None
    full_name: str
    phone: str
    email: str | None
    date_of_birth: date
    address: str | None
    pickup_lat: float | None
    pickup_lng: float | None
    needs_pickup: bool
    preferred_instructor_id: int | None
    preferred_start_hour: int | None
    is_demo: bool
    created_at: datetime


class EnquiryOut(ORM):
    id: int
    name: str
    phone: str
    source: EnquirySource
    course_interest_id: int | None
    status: EnquiryStatus
    follow_up_on: date | None
    notes: str | None
    converted_student_id: int | None
    is_demo: bool
    created_at: datetime


class LessonOut(ORM):
    id: int
    enrollment_id: int
    student_id: int
    instructor_id: int
    vehicle_id: int
    start_at: datetime
    end_at: datetime
    status: LessonStatus
    is_extra: bool
    allocation_source: str
    cancelled_at: datetime | None
    cancel_reason: str | None
    cancel_category: str | None = None
    support_notes: str | None
    pickup_lat: float | None = None
    pickup_lng: float | None = None
    pickup_address: str | None = None
    student_name: str | None = None
    instructor_name: str | None = None
    vehicle_code: str | None = None
    vehicle_registration: str | None = None

    @classmethod
    def of(cls, l) -> "LessonOut":
        o = cls.model_validate(l)
        o.student_name, o.instructor_name, o.vehicle_code = l.student.full_name, l.instructor.full_name, l.vehicle.code
        o.vehicle_registration = l.vehicle.registration_no
        o.pickup_address = l.student.address if l.pickup_lat is not None else None
        return o


class Page(BaseModel):
    total: int
    items: list
