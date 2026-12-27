from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ADMIN, ANY, get_or_404, require_roles
from app.models import AuditLog, Notification, NotificationRead, User

router = APIRouter(tags=["notifications"])


def _mine(user: User):
    return or_(Notification.user_id == user.id, and_(Notification.user_id.is_(None), Notification.audience_role == user.role_name.value))


def _read_by(user: User):
    return exists().where(NotificationRead.notification_id == Notification.id, NotificationRead.user_id == user.id)


@router.get("/notifications")
def list_notifications(unread_only: bool = False, limit: int = Query(100, ge=1, le=200), db: Session = Depends(get_db),
                       user: User = Depends(require_roles(*ANY))):
    q = select(Notification, _read_by(user).label("is_read")).where(_mine(user))
    if unread_only:
        q = q.where(~_read_by(user))
    rows = db.execute(q.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit)).all()
    return [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "entity_type": n.entity_type, "entity_id": n.entity_id,
             "read": bool(r), "created_at": n.created_at} for n, r in rows]


@router.get("/notifications/unread-count")
def unread_count(db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    return {"unread": db.scalar(select(func.count()).select_from(Notification).where(_mine(user), ~_read_by(user)))}


def _mark(db: Session, user: User, ids: list[int]) -> None:
    if ids:
        db.execute(insert(NotificationRead).values([{"notification_id": i, "user_id": user.id} for i in ids])
                   .on_conflict_do_nothing(index_elements=["notification_id", "user_id"]))


@router.post("/notifications/{nid}/read")
def mark_read(nid: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    n = get_or_404(db, Notification, nid)
    if not (n.user_id == user.id or (n.user_id is None and n.audience_role == user.role_name.value)):
        raise HTTPException(403, "Not your notification")
    _mark(db, user, [n.id])
    db.commit()
    return {"id": n.id, "read": True}


@router.post("/notifications/read-all")
def mark_all_read(db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    ids = list(db.scalars(select(Notification.id).where(_mine(user), ~_read_by(user))))
    _mark(db, user, ids)
    db.commit()
    return {"marked": len(ids)}


@router.get("/audit-logs")
def audit_logs(entity_type: str | None = None, entity_id: int | None = None, action: str | None = Query(None, max_length=60),
               actor_user_id: int | None = None, limit: int = Query(200, ge=1, le=1000), db: Session = Depends(get_db),
               _: User = Depends(require_roles(*ADMIN))):
    q = select(AuditLog)
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    if entity_id:
        q = q.where(AuditLog.entity_id == entity_id)
    if action:
        q = q.where(AuditLog.action.ilike(f"%{action}%"))
    if actor_user_id:
        q = q.where(AuditLog.actor_user_id == actor_user_id)
    names = {u.id: u.full_name for u in db.scalars(select(User))}
    return [{"id": a.id, "actor_user_id": a.actor_user_id, "actor_name": names.get(a.actor_user_id), "action": a.action,
             "entity_type": a.entity_type, "entity_id": a.entity_id, "details": a.details, "created_at": a.created_at}
            for a in db.scalars(q.order_by(AuditLog.id.desc()).limit(limit))]
