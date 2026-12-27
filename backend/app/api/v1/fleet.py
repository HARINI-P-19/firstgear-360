"""Live fleet. One ingestion interface for both real GPS devices and CARLA/demo simulation.
Every location row carries its `source` so simulated positions are never shown as real ones."""
import hmac
import math
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import ADMIN, OFFICE, TEACHING, bearer, get_current_user, get_or_404, require_roles
from app.core.time import now_utc
from app.models import Lesson, RouteSegment, User, Vehicle, VehicleLocation
from app.models.enums import FleetStatus, LessonStatus, LocationSource, RoleName
from app.schemas.common import Lat, Lng

router = APIRouter(prefix="/fleet", tags=["fleet"])


class LocationIn(BaseModel):
    vehicle_id: int | None = None
    vehicle_code: str | None = None
    lat: Lat
    lng: Lng
    speed_kmh: float | None = Field(default=None, ge=0, le=200)
    heading_deg: float | None = Field(default=None, ge=0, lt=360)
    source: LocationSource
    recorded_at: datetime | None = None

    @model_validator(mode="after")
    def one_id(self):
        if (self.vehicle_id is None) == (self.vehicle_code is None):
            raise ValueError("Provide exactly one of vehicle_id or vehicle_code")
        return self


def ingest_auth(request: Request, x_device_key: str | None = Header(default=None),
                creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> str:
    if x_device_key is not None:
        if not hmac.compare_digest(x_device_key.encode(), get_settings().fleet_ingest_key.encode()):
            raise HTTPException(401, "Invalid device key")
        return "device"
    user = get_current_user(request, creds, db)
    if user.role_name not in (RoleName.ADMIN, RoleName.STAFF, RoleName.INSTRUCTOR):
        raise HTTPException(403, "Not allowed to post locations")
    return f"user:{user.id}"


def _store(db: Session, body: LocationIn) -> VehicleLocation:
    v = db.get(Vehicle, body.vehicle_id) if body.vehicle_id else db.scalar(select(Vehicle).where(Vehicle.code == body.vehicle_code))
    if v is None:
        raise HTTPException(404, "Vehicle not found")
    at = body.recorded_at or now_utc()
    if at.tzinfo is None:
        raise HTTPException(422, "recorded_at must include a timezone")
    if at > now_utc() + timedelta(minutes=1):
        raise HTTPException(422, "recorded_at is in the future")
    loc = VehicleLocation(vehicle_id=v.id, lat=body.lat, lng=body.lng, speed_kmh=body.speed_kmh, heading_deg=body.heading_deg,
                          source=body.source, recorded_at=at)
    db.add(loc)
    return loc


@router.post("/location", status_code=201)
def post_location(body: LocationIn, db: Session = Depends(get_db), _: str = Depends(ingest_auth)):
    loc = _store(db, body)
    db.commit()
    return {"id": loc.id, "vehicle_id": loc.vehicle_id, "recorded_at": loc.recorded_at, "source": loc.source.value}


class BatchIn(BaseModel):
    locations: list[LocationIn] = Field(min_length=1, max_length=200)


@router.post("/location/batch", status_code=201)
def post_batch(body: BatchIn, db: Session = Depends(get_db), _: str = Depends(ingest_auth)):
    for l in body.locations:
        _store(db, l)
    db.commit()
    return {"stored": len(body.locations)}


@router.get("/status")
def fleet_status(db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    """Whole-fleet live map: management only. Learners use /client/tracking (their active lesson only)."""
    from app.core import rules
    from app.schemas.common import display_status
    s = get_settings()
    stale_after = rules.get("location_stale_seconds")
    now = now_utc()
    latest_sq = (select(VehicleLocation.vehicle_id, func.max(VehicleLocation.recorded_at).label("t"))
                 .group_by(VehicleLocation.vehicle_id).subquery())
    latest = {l.vehicle_id: l for l in db.scalars(select(VehicleLocation).join(
        latest_sq, (VehicleLocation.vehicle_id == latest_sq.c.vehicle_id) & (VehicleLocation.recorded_at == latest_sq.c.t)))}
    current = {l.vehicle_id: l for l in db.scalars(select(Lesson).where(Lesson.status == LessonStatus.SCHEDULED,
                                                                         Lesson.start_at <= now + timedelta(minutes=30), Lesson.end_at >= now))}
    out = []
    for v in db.scalars(select(Vehicle).order_by(Vehicle.code)).unique():
        loc = latest.get(v.id)
        age = (now - loc.recorded_at).total_seconds() if loc else None
        lesson = current.get(v.id)
        effective = v.fleet_status
        if v.fleet_status not in (FleetStatus.MAINTENANCE, FleetStatus.OFFLINE) and lesson:
            effective = FleetStatus.ON_LESSON if lesson.start_at <= now else FleetStatus.ASSIGNED
        out.append({
            "vehicle_id": v.id, "code": v.code, "registration_no": v.registration_no, "vehicle_type": v.vehicle_type.value,
            "fleet_status": v.fleet_status.value, "effective_status": effective.value, "health_status": v.health_status.value,
            "health_score": v.health_score,
            "location": {"lat": loc.lat, "lng": loc.lng, "speed_kmh": loc.speed_kmh, "heading_deg": loc.heading_deg,
                         "source": loc.source.value, "recorded_at": loc.recorded_at, "age_seconds": int(age),
                         "stale": age > stale_after} if loc else None,
            "display_status": display_status(v, on_lesson=bool(lesson and lesson.start_at <= now), assigned=bool(lesson)),
            "location_missing": loc is None,
            "lesson": {"id": lesson.id, "student_name": lesson.student.full_name, "instructor_name": lesson.instructor.full_name,
                       "start_at": lesson.start_at, "end_at": lesson.end_at} if lesson else None,
        })
    return {"depot": {"lat": s.school_lat, "lng": s.school_lng}, "stale_after_seconds": stale_after,
            "generated_at": now, "vehicles": out}


@router.get("/{vehicle_id}/history")
def history(vehicle_id: int, minutes: int = 120, db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    get_or_404(db, Vehicle, vehicle_id)
    since = now_utc() - timedelta(minutes=max(1, min(minutes, 24 * 60)))
    rows = db.scalars(select(VehicleLocation).where(VehicleLocation.vehicle_id == vehicle_id, VehicleLocation.recorded_at >= since)
                      .order_by(VehicleLocation.recorded_at)).all()
    return [{"lat": r.lat, "lng": r.lng, "source": r.source.value, "recorded_at": r.recorded_at, "speed_kmh": r.speed_kmh} for r in rows]


@router.post("/simulate/tick")
def simulate_tick(db: Session = Depends(get_db), _: User = Depends(require_roles(*ADMIN))):
    """DEMO_SIM: moves every in-service vehicle along a demo route segment loop. Clearly labelled simulated data."""
    s = get_settings()
    segs = list(db.scalars(select(RouteSegment).order_by(RouteSegment.id)))
    now = now_utc()
    moved = 0
    for idx, v in enumerate(db.scalars(select(Vehicle).order_by(Vehicle.id)).unique()):
        if v.fleet_status in (FleetStatus.MAINTENANCE, FleetStatus.OFFLINE) or not segs:
            lat, lng, spd = s.school_lat + 0.0004 * (idx % 4), s.school_lng + 0.0004 * (idx // 4), 0.0
        else:
            path = segs[idx % len(segs)].path
            phase = ((now.timestamp() / 20) + idx * 3) % (2 * (len(path) - 1)) if len(path) > 1 else 0
            k = phase if phase <= len(path) - 1 else 2 * (len(path) - 1) - phase
            a, b = path[int(math.floor(k))], path[min(int(math.floor(k)) + 1, len(path) - 1)]
            f = k - math.floor(k)
            lat, lng, spd = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, 18.0
        db.add(VehicleLocation(vehicle_id=v.id, lat=lat, lng=lng, speed_kmh=spd, source=LocationSource.DEMO_SIM, recorded_at=now))
        moved += 1
    db.commit()
    return {"simulated": True, "vehicles_updated": moved, "source": "DEMO_SIM"}
