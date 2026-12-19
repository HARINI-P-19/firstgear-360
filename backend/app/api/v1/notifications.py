from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ANY, get_or_404, require_roles
from app.core.time import now_utc
from app.models import AuditLog, Notification, User
from app.core.deps import ADMIN

router = APIRouter(tags=["notifications"])


def _mine(user: User):
    return or_(Notification.user_id == user.id, Notification.audience_role == user.role_name.value)


@router.get("/notifications")
def list_notifications(unread_only: bool = False, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    q = select(Notification).where(_mine(user))
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    rows = db.scalars(q.order_by(Notification.created_at.desc()).limit(100)).all()
    return [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "entity_type": n.entity_type, "entity_id": n.entity_id,
             "read": n.read_at is not None, "created_at": n.created_at} for n in rows]


@router.post("/notifications/{nid}/read")
def mark_read(nid: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    n = get_or_404(db, Notification, nid)
    if not (n.user_id == user.id or n.audience_role == user.role_name.value):
        raise HTTPException(403, "Not your notification")
    n.read_at = n.read_at or now_utc()
    db.commit()
    return {"id": n.id, "read": True}


@router.get("/audit-logs")
def audit_logs(entity_type: str | None = None, entity_id: int | None = None, db: Session = Depends(get_db),
               _: User = Depends(require_roles(*ADMIN))):
    q = select(AuditLog)
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    if entity_id:
        q = q.where(AuditLog.entity_id == entity_id)
    return [{"id": a.id, "actor_user_id": a.actor_user_id, "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id,
             "details": a.details, "created_at": a.created_at} for a in db.scalars(q.order_by(AuditLog.id.desc()).limit(200))]
