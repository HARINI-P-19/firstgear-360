from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ADMIN, ANY, OFFICE, TEACHING, get_or_404, require_roles, student_of
from app.models.enums import RoleName
from app.core.time import local_tz, now_utc
from app.models import Lesson, MaintenanceRecord, TrafficFine, User, Vehicle, VehicleAdaptation, VehicleHealthSnapshot
from app.models.enums import AdaptationType, FleetStatus, HealthStatus, LessonStatus, MaintenanceKind, VehicleType
from app.schemas.common import RegNo, VehicleOut
from app.services import reallocation, vehicle_health
from app.services.audit import audit, notify

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


class VehicleIn(BaseModel):
    code: str = Field(pattern=r"^FG-[CS]\d{2,3}$")
    registration_no: RegNo
    vehicle_type: VehicleType
    make_model: str = Field(min_length=2, max_length=80)
    transmission: str = Field("MANUAL", pattern=r"^(MANUAL|AUTOMATIC)$")
    dual_control: bool = False
    fuel_type: str = Field("PETROL", pattern=r"^(PETROL|DIESEL|CNG|EV)$")
    odometer_km: int = Field(0, ge=0, le=2_000_000)
    last_service_on: date | None = None
    last_service_km: int | None = Field(default=None, ge=0)
    service_interval_km: int = Field(5000, ge=500, le=50000)
    insurance_expires_on: date | None = None
    puc_expires_on: date | None = None
    fitness_expires_on: date | None = None


class VehiclePatch(BaseModel):
    odometer_km: int | None = Field(default=None, ge=0, le=2_000_000)
    fuel_level_pct: int | None = Field(default=None, ge=0, le=100)
    make_model: str | None = Field(default=None, min_length=2, max_length=80)
    insurance_expires_on: date | None = None
    puc_expires_on: date | None = None
    fitness_expires_on: date | None = None
    assigned_instructor_id: int | None = None
    service_interval_km: int | None = Field(default=None, ge=500, le=50000)


def _live(db: Session) -> tuple[set[int], set[int]]:
    """Vehicles on a lesson right now, and vehicles with a lesson starting within 30 minutes."""
    now = now_utc()
    on, soon = set(), set()
    for l in db.scalars(select(Lesson).where(Lesson.status == LessonStatus.SCHEDULED, Lesson.start_at <= now + timedelta(minutes=30),
                                             Lesson.end_at >= now)):
        (on if l.start_at <= now else soon).add(l.vehicle_id)
    return on, soon


@router.get("", response_model=list[VehicleOut])
def list_vehicles(db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    """Learners see only vehicles allocated to their own lessons."""
    q = select(Vehicle).order_by(Vehicle.code)
    if user.role_name == RoleName.STUDENT:
        me = student_of(db, user)
        q = q.where(Vehicle.id.in_(select(Lesson.vehicle_id).where(Lesson.student_id == (me.id if me else -1))))
    on, soon = _live(db)
    return [VehicleOut.of(v, v.id in on, v.id in soon) for v in db.scalars(q).unique()]


@router.post("", response_model=VehicleOut, status_code=201)
def create_vehicle(body: VehicleIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN))):
    if body.code[3] != body.vehicle_type.value[0]:
        raise HTTPException(422, "Code prefix must match type: FG-C.. for cars, FG-S.. for scooters")
    v = Vehicle(**body.model_dump())
    db.add(v)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Vehicle code or registration already exists")
    vehicle_health.recompute(db, v, user.id)
    audit(db, user.id, "vehicle.created", "vehicle", v.id, code=v.code)
    db.commit()
    return v


@router.patch("/{vehicle_id}", response_model=VehicleOut)
def update_vehicle(vehicle_id: int, body: VehiclePatch, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    v = get_or_404(db, Vehicle, vehicle_id)
    changes = body.model_dump(exclude_unset=True)
    if "odometer_km" in changes and changes["odometer_km"] < v.odometer_km:
        raise HTTPException(422, "Odometer cannot go backwards")
    if changes.get("assigned_instructor_id") is not None:
        from app.models import Instructor
        i = get_or_404(db, Instructor, changes["assigned_instructor_id"])
        if not (i.can_teach_car if v.vehicle_type.value == "CAR" else i.can_teach_scooter):
            raise HTTPException(422, f"{i.full_name} is not qualified for this vehicle type")
    for k, val in changes.items():
        setattr(v, k, val)
    vehicle_health.recompute(db, v, user.id)
    audit(db, user.id, "vehicle.updated", "vehicle", v.id, fields=list(changes))
    db.commit()
    return v


class StatusIn(BaseModel):
    fleet_status: FleetStatus
    reason: str = Field(min_length=3, max_length=200)


@router.post("/{vehicle_id}/status", response_model=VehicleOut)
def set_status(vehicle_id: int, body: StatusIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    v = get_or_404(db, Vehicle, vehicle_id)
    if body.fleet_status in (FleetStatus.AVAILABLE, FleetStatus.ASSIGNED, FleetStatus.ON_LESSON) and v.health_status in (HealthStatus.UNSAFE, HealthStatus.UNDER_REPAIR):
        raise HTTPException(409, f"{v.code} is {v.health_status.value}; resolve the issue before putting it back in service")
    old = v.fleet_status
    v.fleet_status = body.fleet_status
    audit(db, user.id, "vehicle.fleet_status_changed", "vehicle", v.id, old=old.value, new=body.fleet_status.value, reason=body.reason)
    db.commit()
    return v


# ---------- health ----------
@router.get("/health")
def fleet_health(db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    """Read-only: scores are computed live and nothing is written. POST /vehicles/health/refresh stores changes."""
    out = []
    on, soon = _live(db)
    for v in db.scalars(select(Vehicle).order_by(Vehicle.code)).unique():
        r = vehicle_health.evaluate(db, v)
        out.append({"vehicle_id": v.id, "code": v.code, "registration_no": v.registration_no, "vehicle_type": v.vehicle_type.value,
                    "make_model": v.make_model, "fleet_status": v.fleet_status.value, "stored_status": v.health_status.value,
                    "display_status": VehicleOut.of(v, v.id in on, v.id in soon).display_status, "fuel_level_pct": v.fuel_level_pct,
                    "assigned_instructor_id": v.assigned_instructor_id, **r})
    return out


@router.post("/health/refresh")
def refresh_health(db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    """Store today's health status for every vehicle (dates move on even when nothing is edited)."""
    changed = vehicle_health.refresh_all(db, user.id)
    db.commit()
    return {"vehicles_changed": changed}


@router.get("/{vehicle_id}/health")
def vehicle_health_detail(vehicle_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    v = get_or_404(db, Vehicle, vehicle_id)
    r = vehicle_health.evaluate(db, v)
    history = db.scalars(select(VehicleHealthSnapshot).where(VehicleHealthSnapshot.vehicle_id == v.id)
                         .order_by(VehicleHealthSnapshot.computed_at.desc()).limit(30)).all()
    records = db.scalars(select(MaintenanceRecord).where(MaintenanceRecord.vehicle_id == v.id).order_by(MaintenanceRecord.occurred_at.desc())).all()
    return {"vehicle": VehicleOut.of(v), "current": r,
            "history": [{"score": h.score, "status": h.status.value, "at": h.computed_at} for h in history],
            "maintenance": [maint_out(m) for m in records]}


def maint_out(m: MaintenanceRecord) -> dict:
    return {"id": m.id, "vehicle_id": m.vehicle_id, "kind": m.kind.value, "description": m.description, "cost": m.cost,
            "odometer_km": m.odometer_km, "occurred_at": m.occurred_at, "resolved": m.resolved, "resolved_at": m.resolved_at,
            "is_simulated": m.is_simulated}


class MaintenanceIn(BaseModel):
    kind: MaintenanceKind
    description: str = Field(min_length=3, max_length=500)
    cost: Decimal = Field(Decimal("0"), ge=0, le=1_000_000)
    odometer_km: int | None = Field(default=None, ge=0)
    occurred_at: datetime | None = None


@router.post("/{vehicle_id}/maintenance", status_code=201)
def add_maintenance(vehicle_id: int, body: MaintenanceIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    v = get_or_404(db, Vehicle, vehicle_id)
    if body.kind == MaintenanceKind.BREAKDOWN:
        raise HTTPException(422, "Report breakdowns through /vehicles/{id}/incident so affected lessons are handled")
    m = MaintenanceRecord(vehicle_id=v.id, kind=body.kind, description=body.description, cost=body.cost,
                          odometer_km=body.odometer_km, occurred_at=body.occurred_at or now_utc(), resolved=True)
    db.add(m)
    if body.kind == MaintenanceKind.SERVICE:
        v.last_service_on = (body.occurred_at or now_utc()).date()
        v.last_service_km = body.odometer_km or v.odometer_km
    if body.odometer_km and body.odometer_km > v.odometer_km:
        v.odometer_km = body.odometer_km
    db.flush()
    vehicle_health.recompute(db, v, user.id)
    audit(db, user.id, "vehicle.maintenance_added", "vehicle", v.id, kind=body.kind.value, cost=str(body.cost))
    db.commit()
    return maint_out(m)


class IncidentIn(BaseModel):
    description: str = Field(min_length=3, max_length=500)
    simulated: bool = Field(False, description="Demo incidents are labelled as simulated")


@router.post("/{vehicle_id}/incident", status_code=201)
def report_incident(vehicle_id: int, body: IncidentIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    """Breakdown workflow: mark unavailable -> record -> find affected lessons -> CP-SAT proposal (not applied)."""
    v = get_or_404(db, Vehicle, vehicle_id)
    m = MaintenanceRecord(vehicle_id=v.id, kind=MaintenanceKind.BREAKDOWN, description=body.description, occurred_at=now_utc(),
                          resolved=False, odometer_km=v.odometer_km, is_simulated=body.simulated)
    db.add(m)
    old = v.fleet_status
    v.fleet_status = FleetStatus.MAINTENANCE
    db.flush()
    vehicle_health.recompute(db, v, user.id)
    audit(db, user.id, "vehicle.breakdown", "vehicle", v.id, old=old.value, new="MAINTENANCE", simulated=body.simulated)
    notify(db, role="ADMIN", kind="VEHICLE_BREAKDOWN", title=f"{v.code} breakdown" + (" (SIMULATED)" if body.simulated else ""),
           body=body.description, entity_type="vehicle", entity_id=v.id)
    p = reallocation.propose(db, trigger=f"{'[SIMULATED] ' if body.simulated else ''}{v.code} breakdown: {body.description}",
                             actor_id=user.id, vehicle_id=v.id)
    db.commit()
    from app.api.v1.scheduling import proposal_out
    return {"maintenance": maint_out(m), "vehicle": VehicleOut.model_validate(v), "proposal": proposal_out(p)}


class ResolveIn(BaseModel):
    note: str = Field(min_length=3, max_length=300)
    cost: Decimal = Field(Decimal("0"), ge=0, le=1_000_000)


@router.post("/maintenance/{record_id}/resolve")
def resolve(record_id: int, body: ResolveIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    """Authorized staff clear a breakdown restriction (recorded in audit log)."""
    m = get_or_404(db, MaintenanceRecord, record_id)
    if m.resolved:
        raise HTTPException(409, "Already resolved")
    m.resolved, m.resolved_at, m.resolved_by = True, now_utc(), user.id
    m.cost = Decimal(m.cost) + body.cost
    m.description = f"{m.description} | Resolved: {body.note}"
    v = db.get(Vehicle, m.vehicle_id)
    db.flush()
    r = vehicle_health.recompute(db, v, user.id)
    if v.fleet_status == FleetStatus.MAINTENANCE and v.health_status not in (HealthStatus.UNSAFE, HealthStatus.UNDER_REPAIR):
        v.fleet_status = FleetStatus.AVAILABLE
    audit(db, user.id, "vehicle.breakdown_resolved", "vehicle", v.id, record=m.id)
    db.commit()
    return {"maintenance": maint_out(m), "health": r, "fleet_status": v.fleet_status.value}


# ---------- adaptations ----------
class AdaptationIn(BaseModel):
    adaptation: AdaptationType


class VerifyAdaptationIn(BaseModel):
    verified_by: str = Field(min_length=3, max_length=120, description="Certifying professional / workshop")


@router.post("/{vehicle_id}/adaptations", response_model=VehicleOut, status_code=201)
def add_adaptation(vehicle_id: int, body: AdaptationIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN))):
    v = get_or_404(db, Vehicle, vehicle_id)
    if any(a.adaptation == body.adaptation for a in v.adaptations):
        raise HTTPException(409, "Adaptation already recorded")
    v.adaptations.append(VehicleAdaptation(adaptation=body.adaptation))
    audit(db, user.id, "vehicle.adaptation_added", "vehicle", v.id, adaptation=body.adaptation.value)
    db.commit()
    return v


@router.post("/adaptations/{adaptation_id}/verify", response_model=VehicleOut)
def verify_adaptation(adaptation_id: int, body: VerifyAdaptationIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN))):
    a = get_or_404(db, VehicleAdaptation, adaptation_id)
    a.is_verified, a.verified_by, a.verified_on = True, body.verified_by, date.today()
    audit(db, user.id, "vehicle.adaptation_verified", "vehicle", a.vehicle_id, adaptation=a.adaptation.value, by=body.verified_by)
    db.commit()
    return a.vehicle


# ---------- traffic fines ----------
class FineIn(BaseModel):
    vehicle_id: int
    challan_no: str = Field(pattern=r"^[A-Z0-9/-]{4,40}$")
    offence: str = Field(min_length=3, max_length=200)
    amount: Decimal = Field(gt=0, le=100000)
    occurred_at: datetime


def fine_out(f: TrafficFine, db: Session) -> dict:
    from app.models import Instructor, Student
    i = db.get(Instructor, f.instructor_id) if f.instructor_id else None
    s = db.get(Student, f.student_id) if f.student_id else None
    return {"id": f.id, "vehicle_id": f.vehicle_id, "challan_no": f.challan_no, "offence": f.offence, "amount": f.amount,
            "occurred_at": f.occurred_at, "lesson_id": f.lesson_id, "instructor_name": i.full_name if i else None,
            "student_name": s.full_name if s else None, "is_paid": f.is_paid, "traced": f.lesson_id is not None}


@router.post("/fines", status_code=201)
def record_fine(body: FineIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    """Traces the fine to the lesson (and so instructor + learner) that had the vehicle at that time."""
    get_or_404(db, Vehicle, body.vehicle_id)
    at = body.occurred_at if body.occurred_at.tzinfo else body.occurred_at.replace(tzinfo=local_tz())
    l = db.scalar(select(Lesson).where(Lesson.vehicle_id == body.vehicle_id, Lesson.start_at <= at + timedelta(minutes=10),
                                       Lesson.end_at >= at - timedelta(minutes=10),
                                       Lesson.status.in_([LessonStatus.SCHEDULED, LessonStatus.COMPLETED])))
    f = TrafficFine(**{**body.model_dump(), "occurred_at": at}, lesson_id=l.id if l else None,
                    instructor_id=l.instructor_id if l else None, student_id=l.student_id if l else None)
    db.add(f)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Challan already recorded")
    audit(db, user.id, "fine.recorded", "traffic_fine", f.id, traced=bool(l))
    db.commit()
    return fine_out(f, db)


@router.get("/fines/list")
def list_fines(db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    return [fine_out(f, db) for f in db.scalars(select(TrafficFine).order_by(TrafficFine.occurred_at.desc()))]
