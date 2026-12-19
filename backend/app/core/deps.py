from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_token
from app.models import Instructor, Student, User
from app.models.enums import RoleName

bearer = HTTPBearer(auto_error=False)


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = decode_token(creds.credentials)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User inactive or missing")
    return user


def require_roles(*roles: RoleName) -> Callable[..., User]:
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role_name not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role: {', '.join(r.value for r in roles)}")
        return user
    return checker


ADMIN = (RoleName.ADMIN,)
OFFICE = (RoleName.ADMIN, RoleName.STAFF)
TEACHING = (RoleName.ADMIN, RoleName.STAFF, RoleName.INSTRUCTOR)
ANY = tuple(RoleName)


def instructor_of(db: Session, user: User) -> Instructor | None:
    return db.query(Instructor).filter(Instructor.user_id == user.id).one_or_none()


def student_of(db: Session, user: User) -> Student | None:
    return db.query(Student).filter(Student.user_id == user.id).one_or_none()


def ensure_student_access(db: Session, user: User, student_id: int) -> None:
    """Students can only touch their own records. Staff/admin/instructors may see all learners."""
    if user.role_name == RoleName.STUDENT:
        me = student_of(db, user)
        if me is None or me.id != student_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only access your own records")


def get_or_404(db: Session, model, obj_id: int, label: str | None = None):
    obj = db.get(model, obj_id)
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{label or model.__name__} {obj_id} not found")
    return obj
