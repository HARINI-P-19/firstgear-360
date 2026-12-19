from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog, Notification


def audit(db: Session, actor_id: int | None, action: str, entity_type: str, entity_id: int | None, **details: Any) -> None:
    db.add(AuditLog(actor_user_id=actor_id, action=action, entity_type=entity_type, entity_id=entity_id,
                    details={k: (str(v) if not isinstance(v, (int, float, bool, str, list, dict, type(None))) else v) for k, v in details.items()}))


def notify(db: Session, *, title: str, body: str, kind: str, user_id: int | None = None, role: str | None = None,
           entity_type: str | None = None, entity_id: int | None = None) -> None:
    db.add(Notification(user_id=user_id, audience_role=role, kind=kind, title=title, body=body,
                        entity_type=entity_type, entity_id=entity_id))
