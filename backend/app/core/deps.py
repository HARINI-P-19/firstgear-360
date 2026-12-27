from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select, union
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decode_token
from app.models import Instructor, Lesson, Student, User
from app.models.enums import RoleName

bearer = HTTPBearer(auto_error=False)
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = "x-fg-client"


def _user_from_token(db: Session, token: str) -> User:
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session", headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User inactive or missing")
    if int(payload.get("tv", 0)) != user.token_version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session was signed out. Please sign in again.")
    return user


def get_current_user(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                     db: Session = Depends(get_db)) -> User:
    """Bearer token (API clients, Swagger, devices) or the httpOnly session cookie (the web app).
    Cookie-authenticated writes must carry the X-FG-Client header: a custom header cannot be sent cross-site
    without a CORS preflight, which blocks cross-site request forgery."""
    if creds is not None:
        return _user_from_token(db, creds.credentials)
    cookie = request.cookies.get(get_settings().session_cookie_name)
    if not cookie:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    if request.method not in SAFE_METHODS and request.headers.get(CSRF_HEADER) != "web":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing X-FG-Client header")
    return _user_from_token(db, cookie)


def require_roles(*roles: RoleName) -> Callable[..., User]:
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role_name not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role: {', '.join(r.value for r in roles)}")
        return user
    return checker


ADMIN = (RoleName.ADMIN,)
OFFICE = (RoleName.ADMIN, RoleName.STAFF)          # the Management dashboard
TEACHING = (RoleName.ADMIN, RoleName.STAFF, RoleName.INSTRUCTOR)
ANY = tuple(RoleName)


def is_office(user: User) -> bool:
    return user.role_name in OFFICE


def instructor_of(db: Session, user: User) -> Instructor | None:
    return db.query(Instructor).filter(Instructor.user_id == user.id).one_or_none()


def student_of(db: Session, user: User) -> Student | None:
    return db.query(Student).filter(Student.user_id == user.id).one_or_none()


def taught_students_stmt(instructor_id: int):
    """Learners an instructor is responsible for: anyone they have a lesson with, or who is assigned to them."""
    return union(select(Lesson.student_id).where(Lesson.instructor_id == instructor_id),
                 select(Student.id).where(Student.preferred_instructor_id == instructor_id))


def taught_student_ids(db: Session, instructor_id: int) -> set[int]:
    return set(db.scalars(taught_students_stmt(instructor_id)))


def teaches(db: Session, instructor_id: int, student_id: int) -> bool:
    if db.scalar(select(Lesson.id).where(Lesson.instructor_id == instructor_id, Lesson.student_id == student_id).limit(1)):
        return True
    return db.scalar(select(Student.id).where(Student.id == student_id, Student.preferred_instructor_id == instructor_id)) is not None


def ensure_student_access(db: Session, user: User, student_id: int) -> None:
    """Management sees every learner. A learner sees only themself. An instructor sees only learners they teach."""
    if user.role_name == RoleName.STUDENT:
        me = student_of(db, user)
        if me is None or me.id != student_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only access your own records")
    elif user.role_name == RoleName.INSTRUCTOR:
        me = instructor_of(db, user)
        if me is None or not teaches(db, me.id, student_id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only access learners you teach")


def require_instructor(db: Session, user: User) -> Instructor:
    me = instructor_of(db, user)
    if me is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No instructor record linked to this login")
    return me


def require_student(db: Session, user: User) -> Student:
    me = student_of(db, user)
    if me is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No student record linked to this login")
    return me


def get_or_404(db: Session, model, obj_id: int, label: str | None = None):
    obj = db.get(model, obj_id)
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{label or model.__name__} {obj_id} not found")
    return obj


def mask(value: str | None, keep: int = 4) -> str | None:
    """Show only the last few characters of an identifier (licence numbers shown to learners)."""
    if not value:
        return value
    return "•" * max(len(value) - keep, 0) + value[-keep:]
