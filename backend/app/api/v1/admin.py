"""Settings & administration: runtime business rules, user accounts and logins."""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import rules
from app.core.database import get_db
from app.core.deps import ADMIN, OFFICE, get_or_404, require_roles
from app.core.security import hash_password
from app.models import AppSetting, Instructor, Role, Student, User
from app.models.enums import RoleName
from app.schemas.common import PersonName
from app.services.audit import audit

router = APIRouter(tags=["settings & administration"])


@router.get("/settings")
def get_settings_view(_: User = Depends(require_roles(*OFFICE))):
    return rules.snapshot()


class SettingIn(BaseModel):
    value: Any


@router.put("/settings/{key}")
def put_setting(key: str, body: SettingIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN))):
    try:
        v = rules.validate(key, body.value)
    except (ValueError, TypeError, ArithmeticError) as e:
        raise HTTPException(422, str(e))
    stored = float(v) if not isinstance(v, (bool, int, str, list)) else v
    if key == "close_hour" and stored <= rules.get("open_hour") or key == "open_hour" and stored >= rules.get("close_hour"):
        raise HTTPException(422, "Opening hour must be before closing hour")
    row = db.get(AppSetting, key)
    old = row.value if row else None
    if row is None:
        db.add(AppSetting(key=key, value=stored, updated_by=user.id))
    else:
        row.value, row.updated_by = stored, user.id
    audit(db, user.id, "settings.changed", "setting", None, key=key, old=old, new=stored)
    db.commit()
    rules.invalidate()
    return next(r for r in rules.snapshot() if r["key"] == key)


@router.delete("/settings/{key}")
def reset_setting(key: str, db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN))):
    if key not in rules.BY_KEY:
        raise HTTPException(404, "Unknown setting")
    row = db.get(AppSetting, key)
    if row:
        db.delete(row)
        audit(db, user.id, "settings.reset", "setting", None, key=key, old=row.value)
        db.commit()
    rules.invalidate()
    return next(r for r in rules.snapshot() if r["key"] == key)


# ---------------------------------------------------------------- users
def user_out(db: Session, u: User) -> dict:
    s = db.scalar(select(Student).where(Student.user_id == u.id))
    i = db.scalar(select(Instructor).where(Instructor.user_id == u.id))
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role_name.value, "is_active": u.is_active,
            "student_id": s.id if s else None, "instructor_id": i.id if i else None, "created_at": u.created_at}


@router.get("/users")
def list_users(db: Session = Depends(get_db), _: User = Depends(require_roles(*ADMIN))):
    return [user_out(db, u) for u in db.scalars(select(User).order_by(User.id))]


class UserIn(BaseModel):
    email: EmailStr
    full_name: PersonName
    role: RoleName
    password: str = Field(min_length=8, max_length=128)


def _role(db: Session, name: RoleName) -> Role:
    return db.scalar(select(Role).where(Role.name == name))


def _new_user(db: Session, email: str, name: str, role: RoleName, password: str) -> User:
    u = User(email=email.lower(), full_name=name, password_hash=hash_password(password), role_id=_role(db, role).id)
    db.add(u)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        raise HTTPException(409, "A user with this email already exists")
    return u


@router.post("/users", status_code=201)
def create_user(body: UserIn, db: Session = Depends(get_db), actor: User = Depends(require_roles(*ADMIN))):
    """Management accounts. Learner and instructor logins are linked to their records (see below)."""
    if body.role not in (RoleName.ADMIN, RoleName.STAFF):
        raise HTTPException(422, "Create learner and instructor logins from their record")
    u = _new_user(db, body.email, body.full_name, body.role, body.password)
    audit(db, actor.id, "user.created", "user", u.id, role=body.role.value)
    db.commit()
    return user_out(db, u)


class LinkIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


@router.post("/users/for-student/{student_id}", status_code=201)
def login_for_student(student_id: int, body: LinkIn, db: Session = Depends(get_db), actor: User = Depends(require_roles(*OFFICE))):
    s = get_or_404(db, Student, student_id)
    if s.user_id:
        raise HTTPException(409, "This learner already has a login")
    u = _new_user(db, body.email, s.full_name, RoleName.STUDENT, body.password)
    s.user_id = u.id
    if not s.email:
        s.email = body.email.lower()
    audit(db, actor.id, "user.created", "user", u.id, role="STUDENT", student_id=s.id)
    db.commit()
    return user_out(db, u)


@router.post("/users/for-instructor/{instructor_id}", status_code=201)
def login_for_instructor(instructor_id: int, body: LinkIn, db: Session = Depends(get_db), actor: User = Depends(require_roles(*ADMIN))):
    i = get_or_404(db, Instructor, instructor_id)
    if i.user_id:
        raise HTTPException(409, "This instructor already has a login")
    u = _new_user(db, body.email, i.full_name, RoleName.INSTRUCTOR, body.password)
    i.user_id = u.id
    audit(db, actor.id, "user.created", "user", u.id, role="INSTRUCTOR", instructor_id=i.id)
    db.commit()
    return user_out(db, u)


class UserPatch(BaseModel):
    full_name: PersonName | None = None
    is_active: bool | None = None
    role: RoleName | None = None


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserPatch, db: Session = Depends(get_db), actor: User = Depends(require_roles(*ADMIN))):
    u = get_or_404(db, User, user_id)
    if u.id == actor.id and (body.is_active is False or (body.role and body.role != actor.role_name)):
        raise HTTPException(422, "You cannot deactivate or demote your own account")
    if body.role and body.role != u.role_name:
        if {body.role, u.role_name} - {RoleName.ADMIN, RoleName.STAFF}:
            raise HTTPException(422, "Only management accounts can switch between Admin and Staff")
        u.role_id = _role(db, body.role).id
        u.token_version += 1
    if body.is_active is not None and body.is_active != u.is_active:
        u.is_active = body.is_active
        u.token_version += 1
    if body.full_name:
        u.full_name = body.full_name
    audit(db, actor.id, "user.updated", "user", u.id, **body.model_dump(exclude_unset=True, mode="json"))
    db.commit()
    db.refresh(u)
    return user_out(db, u)


class ResetIn(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/users/{user_id}/reset-password", status_code=204)
def reset_password(user_id: int, body: ResetIn, db: Session = Depends(get_db), actor: User = Depends(require_roles(*ADMIN))):
    """Sets a temporary password and signs the user out everywhere. Ask them to change it after signing in."""
    u = get_or_404(db, User, user_id)
    u.password_hash = hash_password(body.new_password)
    u.token_version += 1
    audit(db, actor.id, "user.password_reset", "user", u.id)
    db.commit()
