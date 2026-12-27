import ipaddress
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_user, instructor_of, student_of
from app.core.security import create_access_token, hash_password, verify_password
from app.core.time import now_utc
from app.models import LoginAttempt, User
from app.models.enums import RoleName
from app.services.audit import audit

router = APIRouter(prefix="/auth", tags=["auth"])

HOME = {RoleName.ADMIN: "/management", RoleName.STAFF: "/management", RoleName.INSTRUCTOR: "/instructor", RoleName.STUDENT: "/client"}
DASHBOARD = {RoleName.ADMIN: "MANAGEMENT", RoleName.STAFF: "MANAGEMENT", RoleName.INSTRUCTOR: "INSTRUCTOR", RoleName.STUDENT: "CLIENT"}


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class MeOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    dashboard: str
    home: str
    student_id: int | None = None
    instructor_id: int | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: MeOut


def _me(db: Session, u: User) -> MeOut:
    s, i = student_of(db, u), instructor_of(db, u)
    return MeOut(id=u.id, email=u.email, full_name=u.full_name, role=u.role_name.value, dashboard=DASHBOARD[u.role_name],
                 home=HOME[u.role_name], student_id=s.id if s else None, instructor_id=i.id if i else None)


def _in_networks(host: str, networks: list) -> bool:
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(addr in n for n in networks)


def _client_ip(request: Request) -> str:
    """Address used for the per-IP login limit. Browsers reach the API through the Next.js server, so every request
    arrives from its address; X-Forwarded-For is used only when the direct peer is a configured trusted proxy.
    Next.js keeps a client-supplied X-Forwarded-For, so behind it the per-IP limit is best effort (put nginx in front
    and overwrite the header to make it reliable); the per-email limit does not depend on the address."""
    peer = request.client.host if request.client else "unknown"
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd and _in_networks(peer, get_settings().trusted_proxy_networks):
        first = fwd.split(",")[0].strip()
        if first:
            return first[:64]
    return peer[:64]


def _throttled(db: Session, email: str, ip: str) -> bool:
    s = get_settings()
    since = now_utc() - timedelta(minutes=s.login_window_minutes)
    by_email = db.scalar(select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.email == email, LoginAttempt.success.is_(False), LoginAttempt.attempted_at >= since))
    by_ip = db.scalar(select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.ip == ip, LoginAttempt.success.is_(False), LoginAttempt.attempted_at >= since))
    return by_email >= s.login_max_failures_per_email or by_ip >= s.login_max_failures_per_ip


def set_session_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(s.session_cookie_name, token, max_age=s.jwt_expiry_minutes * 60, httponly=True, secure=s.cookie_secure,
                        samesite="lax", path="/")


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email, ip = body.email.lower(), _client_ip(request)
    if _throttled(db, email, ip):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"Too many failed sign-in attempts. Try again in {get_settings().login_window_minutes} minutes.")
    u = db.scalar(select(User).where(User.email == email))
    ok = u is not None and u.is_active and verify_password(body.password, u.password_hash)
    db.add(LoginAttempt(email=email, ip=ip, success=ok))
    db.commit()
    if not ok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    token = create_access_token(u.id, u.role_name.value, u.token_version)
    set_session_cookie(response, token)
    # The token is also returned for API clients (Swagger, scripts). The web app relies on the httpOnly cookie only.
    return TokenOut(access_token=token, user=_me(db, u))


@router.post("/logout", status_code=204)
def logout(response: Response, everywhere: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if everywhere:
        user.token_version += 1
        audit(db, user.id, "auth.logout_everywhere", "user", user.id)
        db.commit()
    response.delete_cookie(get_settings().session_cookie_name, path="/")


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _me(db, user)


class PasswordIn(BaseModel):
    current_password: str = Field(min_length=6, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/change-password", status_code=204)
def change_password(body: PasswordIn, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(422, "Current password is incorrect")
    if body.new_password == body.current_password:
        raise HTTPException(422, "Choose a password different from the current one")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # signs out every other session
    audit(db, user.id, "auth.password_changed", "user", user.id)
    db.commit()
    set_session_cookie(response, create_access_token(user.id, user.role_name.value, user.token_version))
