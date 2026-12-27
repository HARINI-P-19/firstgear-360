"""Vehicle condition inspections (instructor checklist with photos), the fleet maintenance register and fines."""
import secrets
from datetime import timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import OFFICE, TEACHING, get_or_404, is_office, require_roles
from app.core.time import now_utc
from app.models import InspectionPhoto, MaintenanceRecord, TrafficFine, User, Vehicle, VehicleInspection
from app.models.enums import INSPECTION_ITEMS, FleetStatus, InspectionResult, MaintenanceKind
from app.services import documents as doc_svc, reallocation, vehicle_health
from app.services.audit import audit, notify

router = APIRouter(tags=["maintenance & inspections"])
ITEM_STATES = ("OK", "ATTENTION", "FAIL")
MAX_PHOTOS = 6


class ItemIn(BaseModel):
    status: str = Field(pattern=r"^(OK|ATTENTION|FAIL)$")
    note: str | None = Field(default=None, max_length=300)


class InspectionIn(BaseModel):
    items: dict[str, ItemIn]
    fuel_level_pct: int | None = Field(default=None, ge=0, le=100)
    odometer_km: int | None = Field(default=None, ge=0, le=2_000_000)
    remarks: str | None = Field(default=None, max_length=2000)

    @field_validator("items")
    @classmethod
    def all_items(cls, v: dict[str, ItemIn]) -> dict[str, ItemIn]:
        missing = [k for k in INSPECTION_ITEMS if k not in v]
        extra = [k for k in v if k not in INSPECTION_ITEMS]
        if missing or extra:
            raise ValueError(f"Checklist must cover exactly: {', '.join(INSPECTION_ITEMS)}")
        for k, it in v.items():
            if it.status != "OK" and not (it.note or "").strip():
                raise ValueError(f"Describe the defect for {k.replace('_', ' ').lower()}")
        return v


def insp_out(i: VehicleInspection, db: Session) -> dict:
    v = db.get(Vehicle, i.vehicle_id)
    who = db.get(User, i.inspector_user_id) if i.inspector_user_id else None
    return {"id": i.id, "vehicle_id": i.vehicle_id, "vehicle_code": v.code, "registration_no": v.registration_no, "items": i.items,
            "result": i.result.value, "fuel_level_pct": i.fuel_level_pct, "odometer_km": i.odometer_km, "remarks": i.remarks,
            "inspector_name": who.full_name if who else None, "created_at": i.created_at, "cleared": i.cleared, "cleared_at": i.cleared_at,
            "clearance_note": i.clearance_note, "photos": [{"id": p.id, "mime_type": p.mime_type, "size_bytes": p.size_bytes} for p in i.photos]}


@router.post("/vehicles/{vehicle_id}/inspections", status_code=201)
def submit_inspection(vehicle_id: int, body: InspectionIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    """Any FAIL makes the vehicle UNSAFE: it is blocked from allocation, management is alerted and a substitution
    proposal is prepared for its upcoming lessons. ATTENTION items alert management without blocking."""
    v = get_or_404(db, Vehicle, vehicle_id)
    states = {k: it.status for k, it in body.items.items()}
    result = InspectionResult.FAIL if "FAIL" in states.values() else InspectionResult.ATTENTION if "ATTENTION" in states.values() else InspectionResult.PASS
    if body.odometer_km is not None and body.odometer_km < v.odometer_km:
        raise HTTPException(422, f"Odometer reading is lower than the recorded {v.odometer_km} km")
    i = VehicleInspection(vehicle_id=v.id, inspector_user_id=user.id, items={k: it.model_dump() for k, it in body.items.items()},
                          result=result, fuel_level_pct=body.fuel_level_pct, odometer_km=body.odometer_km, remarks=body.remarks,
                          cleared=result != InspectionResult.FAIL)
    db.add(i)
    if body.fuel_level_pct is not None:
        v.fuel_level_pct = body.fuel_level_pct
    if body.odometer_km is not None:
        v.odometer_km = body.odometer_km
    db.flush()
    vehicle_health.recompute(db, v, user.id)
    audit(db, user.id, "vehicle.inspected", "vehicle", v.id, inspection=i.id, result=result.value)
    proposal = None
    bad = [k.replace("_", " ").lower() for k, st in states.items() if st != "OK"]
    if result == InspectionResult.FAIL:
        for role in ("ADMIN", "STAFF"):
            notify(db, role=role, kind="INSPECTION_FAILED", title=f"{v.code} failed inspection: blocked",
                   body=f"Defects: {', '.join(bad)}. Clear it after repair.", entity_type="vehicle_inspection", entity_id=i.id)
        proposal = reallocation.propose(db, trigger=f"{v.code} failed inspection ({', '.join(bad)})", actor_id=user.id, vehicle_id=v.id)
    elif result == InspectionResult.ATTENTION:
        for role in ("ADMIN", "STAFF"):
            notify(db, role=role, kind="INSPECTION_ATTENTION", title=f"{v.code} needs attention",
                   body=f"Reported: {', '.join(bad)}", entity_type="vehicle_inspection", entity_id=i.id)
    db.commit()
    out = insp_out(i, db)
    out["proposal_id"] = proposal.id if proposal else None
    return out


@router.get("/vehicles/{vehicle_id}/inspections")
def vehicle_inspections(vehicle_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles(*TEACHING))):
    get_or_404(db, Vehicle, vehicle_id)
    return [insp_out(i, db) for i in db.scalars(select(VehicleInspection).where(VehicleInspection.vehicle_id == vehicle_id)
                                                 .order_by(VehicleInspection.id.desc()).limit(50))]


@router.get("/inspections")
def list_inspections(pending_only: bool = False, limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db),
                     _: User = Depends(require_roles(*OFFICE))):
    q = select(VehicleInspection).order_by(VehicleInspection.id.desc())
    if pending_only:
        q = q.where(VehicleInspection.cleared.is_(False))
    return [insp_out(i, db) for i in db.scalars(q.limit(limit))]


class ClearIn(BaseModel):
    note: str = Field(min_length=3, max_length=300, description="What was repaired / checked (audited)")


@router.post("/inspections/{inspection_id}/clear")
def clear_inspection(inspection_id: int, body: ClearIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    """Authorised clearance after repair: the vehicle can be allocated again."""
    i = get_or_404(db, VehicleInspection, inspection_id)
    if i.cleared:
        raise HTTPException(409, "Already cleared")
    i.cleared, i.cleared_by, i.cleared_at, i.clearance_note = True, user.id, now_utc(), body.note
    v = db.get(Vehicle, i.vehicle_id)
    db.flush()
    r = vehicle_health.recompute(db, v, user.id)
    audit(db, user.id, "vehicle.inspection_cleared", "vehicle", v.id, inspection=i.id, note=body.note)
    db.commit()
    return {"inspection": insp_out(i, db), "health": r}


@router.post("/inspections/{inspection_id}/photos", status_code=201)
async def upload_photos(inspection_id: int, files: list[UploadFile] = File(...), db: Session = Depends(get_db),
                        user: User = Depends(require_roles(*TEACHING))):
    i = get_or_404(db, VehicleInspection, inspection_id)
    if not is_office(user) and i.inspector_user_id != user.id:
        raise HTTPException(403, "Only the inspector or management can add photos")
    if len(i.photos) + len(files) > MAX_PHOTOS:
        raise HTTPException(422, f"At most {MAX_PHOTOS} photos per inspection")
    limit = get_settings().max_upload_mb * 1024 * 1024
    folder = Path(get_settings().upload_dir) / "inspections"
    folder.mkdir(parents=True, exist_ok=True)
    for f in files:
        data = await f.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, f"{f.filename}: larger than {get_settings().max_upload_mb} MB")
        mime = doc_svc.sniff_mime(data[:16])
        if mime not in ("image/jpeg", "image/png"):
            raise HTTPException(415, f"{f.filename}: only JPG or PNG photos")
        name = f"{secrets.token_hex(16)}{'.jpg' if mime == 'image/jpeg' else '.png'}"
        (folder / name).write_bytes(data)
        i.photos.append(InspectionPhoto(stored_name=name, mime_type=mime, size_bytes=len(data), sha256=doc_svc.sha256(data), uploaded_by=user.id))
    audit(db, user.id, "vehicle.inspection_photos", "vehicle", i.vehicle_id, inspection=i.id, count=len(files))
    db.commit()
    return insp_out(i, db)


@router.get("/inspections/{inspection_id}/photos/{photo_id}")
def get_photo(inspection_id: int, photo_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles(*TEACHING))):
    p = get_or_404(db, InspectionPhoto, photo_id)
    if p.inspection_id != inspection_id:
        raise HTTPException(404, "Photo not found")
    return FileResponse(Path(get_settings().upload_dir) / "inspections" / p.stored_name, media_type=p.mime_type)


# ---------- fleet-wide maintenance register ----------
@router.get("/maintenance")
def maintenance_register(kind: MaintenanceKind | None = None, open_only: bool = False, vehicle_id: int | None = None,
                         days: int = Query(180, ge=1, le=3650), db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    q = select(MaintenanceRecord).where(MaintenanceRecord.occurred_at >= now_utc() - timedelta(days=days))
    if kind:
        q = q.where(MaintenanceRecord.kind == kind)
    if open_only:
        q = q.where(MaintenanceRecord.resolved.is_(False))
    if vehicle_id:
        q = q.where(MaintenanceRecord.vehicle_id == vehicle_id)
    codes = {v.id: v.code for v in db.scalars(select(Vehicle)).unique()}
    return [{"id": m.id, "vehicle_id": m.vehicle_id, "vehicle_code": codes.get(m.vehicle_id), "kind": m.kind.value, "description": m.description,
             "cost": m.cost, "odometer_km": m.odometer_km, "occurred_at": m.occurred_at, "resolved": m.resolved, "resolved_at": m.resolved_at,
             "is_simulated": m.is_simulated} for m in db.scalars(q.order_by(MaintenanceRecord.occurred_at.desc()).limit(500))]


@router.post("/vehicles/fines/{fine_id}/paid")
def mark_fine_paid(fine_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    f = get_or_404(db, TrafficFine, fine_id)
    if f.is_paid:
        raise HTTPException(409, "Already marked paid")
    f.is_paid = True
    audit(db, user.id, "fine.paid", "traffic_fine", f.id, amount=str(f.amount))
    db.commit()
    return {"id": f.id, "is_paid": True}
