"""Transparent, rule-based vehicle health score (NOT machine learning, NOT predictive).

Score = 100 - service_penalty - maintenance_penalty - breakdown_penalty - compliance_penalty, floored at 0.
Every penalty is bounded and comes with a human-readable reason (stored in vehicle_health.breakdown).

  service_penalty      0..30  overdue by km or days: 15 + 5 per 1,000 km / 15 days overdue (cap 30);
                              due within 500 km / 7 days: 5
  maintenance_penalty  0..20  5 per repair in the last 90 days
  breakdown_penalty    0..30  30 if a breakdown is unresolved, else 7 per breakdown in last 180 days (cap 21)
  compliance_penalty   0..40  insurance or fitness expired: 40, PUC expired: 20, any expiring in 15 days: 5 each

A failed instructor inspection that management has not cleared makes the vehicle UNSAFE regardless of score.

Status precedence: UNDER_REPAIR (open breakdown) > UNSAFE (failed inspection, insurance/fitness expired or score < 40)
> MAINTENANCE_DUE (service overdue, PUC expired or score < 60) > INSPECTION_REQUIRED (anything expiring
soon, recent breakdown or score < 80) > HEALTHY.
"""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import now_utc, to_local
from app.models import MaintenanceRecord, Vehicle, VehicleHealthSnapshot
from app.models.enums import HealthStatus, MaintenanceKind
from app.services.audit import audit, notify


def score_vehicle(v: Vehicle, records: list[MaintenanceRecord], today: date, failed_inspection: str | None = None) -> dict:
    reasons: dict[str, list[str]] = {"service": [], "maintenance": [], "breakdown": [], "compliance": [], "inspection": []}
    flags = set()
    if failed_inspection:
        flags.add("failed_inspection")
        reasons["inspection"].append(failed_inspection)

    # Service
    service = 0
    km_since = v.odometer_km - (v.last_service_km or 0)
    km_over = km_since - v.service_interval_km
    days_over = (today - v.last_service_on).days - v.service_interval_days if v.last_service_on else None
    if km_over > 0 or (days_over is not None and days_over > 0):
        units = max(km_over / 1000 if km_over > 0 else 0, (days_over or 0) / 15 if days_over and days_over > 0 else 0)
        service = min(30, 15 + int(5 * units))
        flags.add("service_overdue")
        if km_over > 0:
            reasons["service"].append(f"Service overdue by {km_over} km")
        if days_over and days_over > 0:
            reasons["service"].append(f"Service overdue by {days_over} days")
    elif km_over > -500 or (days_over is not None and days_over > -7):
        service = 5
        flags.add("expiring_soon")
        reasons["service"].append("Service due soon")
    if v.last_service_on is None:
        reasons["service"].append("No service date recorded")

    # Maintenance (repairs, last 90 days)
    cutoff90 = now_utc() - timedelta(days=90)
    repairs = [r for r in records if r.kind == MaintenanceKind.REPAIR and r.occurred_at >= cutoff90]
    maintenance = min(20, 5 * len(repairs))
    if repairs:
        reasons["maintenance"].append(f"{len(repairs)} repair(s) in the last 90 days")

    # Breakdowns
    open_bd = [r for r in records if r.kind == MaintenanceKind.BREAKDOWN and not r.resolved]
    cutoff180 = now_utc() - timedelta(days=180)
    recent_bd = [r for r in records if r.kind == MaintenanceKind.BREAKDOWN and r.resolved and r.occurred_at >= cutoff180]
    if open_bd:
        breakdown = 30
        flags.add("open_breakdown")
        reasons["breakdown"].append(f"Unresolved breakdown: {open_bd[0].description[:80]}")
    else:
        breakdown = min(21, 7 * len(recent_bd))
        if recent_bd:
            flags.add("recent_breakdown")
            reasons["breakdown"].append(f"{len(recent_bd)} resolved breakdown(s) in 180 days")

    # Compliance
    compliance = 0
    for label, d, expired_pen, legal in (("Insurance", v.insurance_expires_on, 40, True),
                                         ("Fitness certificate", v.fitness_expires_on, 40, True),
                                         ("Pollution (PUC) certificate", v.puc_expires_on, 20, False)):
        if d is None:
            continue
        if d < today:
            compliance += expired_pen
            flags.add("legal_expired" if legal else "puc_expired")
            reasons["compliance"].append(f"{label} expired on {d.isoformat()}")
        elif d <= today + timedelta(days=15):
            compliance += 5
            flags.add("expiring_soon")
            reasons["compliance"].append(f"{label} expires on {d.isoformat()}")
    compliance = min(40, compliance)

    score = max(0, 100 - service - maintenance - breakdown - compliance)
    if "open_breakdown" in flags:
        status = HealthStatus.UNDER_REPAIR
    elif "legal_expired" in flags or "failed_inspection" in flags or score < 40:
        status = HealthStatus.UNSAFE
    elif "service_overdue" in flags or "puc_expired" in flags or score < 60:
        status = HealthStatus.MAINTENANCE_DUE
    elif flags & {"expiring_soon", "recent_breakdown"} or score < 80:
        status = HealthStatus.INSPECTION_REQUIRED
    else:
        status = HealthStatus.HEALTHY
    return {"score": score, "status": status.value,
            "penalties": {"service": service, "maintenance": maintenance, "breakdown": breakdown, "compliance": compliance},
            "reasons": reasons, "formula": "100 - service - maintenance - breakdown - compliance"}


def evaluate(db: Session, v: Vehicle) -> dict:
    """Pure read: the current score and reasons, nothing written."""
    from app.services.booking import failed_inspection
    records = list(db.scalars(select(MaintenanceRecord).where(MaintenanceRecord.vehicle_id == v.id)))
    fi = failed_inspection(db, v.id)
    failed = None
    if fi:
        bad = [k.replace("_", " ").lower() for k, it in fi.items.items() if (it or {}).get("status") == "FAIL"]
        failed = f"Inspection #{fi.id} failed ({', '.join(bad) or 'see remarks'}); awaiting management clearance"
    return score_vehicle(v, records, to_local(now_utc()).date(), failed)


def recompute(db: Session, v: Vehicle, actor_id: int | None = None) -> dict:
    """Re-score after a change. A history snapshot is stored only when the score or status actually changed."""
    result = evaluate(db, v)
    new_status = HealthStatus(result["status"])
    changed = new_status != v.health_status or result["score"] != v.health_score
    if new_status != v.health_status:
        audit(db, actor_id, "vehicle.health_status_changed", "vehicle", v.id, old=v.health_status.value, new=new_status.value,
              reasons=result["reasons"])
        if new_status in (HealthStatus.UNSAFE, HealthStatus.UNDER_REPAIR, HealthStatus.MAINTENANCE_DUE):
            notify(db, role="ADMIN", kind="VEHICLE_ALERT", title=f"{v.code} is {new_status.value}",
                   body="; ".join(sum(result["reasons"].values(), [])) or "Health status changed", entity_type="vehicle", entity_id=v.id)
    has_history = db.scalar(select(VehicleHealthSnapshot.id).where(VehicleHealthSnapshot.vehicle_id == v.id).limit(1)) is not None
    v.health_status = new_status
    v.health_score = result["score"]
    if changed or not has_history:
        db.add(VehicleHealthSnapshot(vehicle_id=v.id, score=result["score"], status=new_status, breakdown=result))
    return result


def refresh_all(db: Session, actor_id: int | None = None) -> int:
    """Daily-style refresh (dates move on even when nothing is edited). Returns how many vehicles changed status."""
    n = 0
    for v in db.scalars(select(Vehicle)).unique():
        before = v.health_status
        recompute(db, v, actor_id)
        n += before != v.health_status
    return n
