from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ADMIN, ANY, get_or_404, require_roles
from app.models import Course, User
from app.models.enums import VehicleType
from app.schemas.common import CourseOut
from app.services.audit import audit

router = APIRouter(prefix="/courses", tags=["courses"])


class CourseIn(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9_]{2,32}$")
    name: str = Field(min_length=3, max_length=120)
    vehicle_type: VehicleType
    lesson_count: int = Field(ge=0, le=200)
    lesson_minutes: int = Field(ge=15, le=180)
    price: Decimal = Field(ge=0, le=500000)
    per_lesson_price: Decimal | None = Field(default=None, ge=0, le=50000)
    includes_licence: bool = False
    description: str | None = Field(default=None, max_length=500)
    duration_weeks: int | None = Field(default=None, ge=1, le=104)
    simulator_sessions: int = Field(0, ge=0, le=50)
    pickup_option: str = Field("OPTIONAL", pattern=r"^(NONE|OPTIONAL|INCLUDED)$")
    discount_percent: Decimal = Field(Decimal("0"), ge=0, le=50, description="Applied to the course fee at enrolment")


class CoursePatch(BaseModel):
    """Changes apply to new enrolments; existing enrolments keep the lessons and fee they signed up for."""
    name: str | None = Field(default=None, min_length=3, max_length=120)
    price: Decimal | None = Field(default=None, ge=0, le=500000)
    per_lesson_price: Decimal | None = Field(default=None, ge=0, le=50000)
    is_active: bool | None = None
    lesson_count: int | None = Field(default=None, ge=0, le=200)
    lesson_minutes: int | None = Field(default=None, ge=15, le=180)
    description: str | None = Field(default=None, max_length=500)
    duration_weeks: int | None = Field(default=None, ge=1, le=104)
    simulator_sessions: int | None = Field(default=None, ge=0, le=50)
    pickup_option: str | None = Field(default=None, pattern=r"^(NONE|OPTIONAL|INCLUDED)$")
    discount_percent: Decimal | None = Field(default=None, ge=0, le=50)


@router.get("", response_model=list[CourseOut])
def list_courses(db: Session = Depends(get_db), _: User = Depends(require_roles(*ANY))):
    return db.scalars(select(Course).order_by(Course.id)).all()


@router.post("", response_model=CourseOut, status_code=201)
def create_course(body: CourseIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN))):
    c = Course(**body.model_dump())
    db.add(c)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Course code already exists")
    audit(db, user.id, "course.created", "course", c.id, code=c.code)
    db.commit()
    return c


@router.patch("/{course_id}", response_model=CourseOut)
def update_course(course_id: int, body: CoursePatch, db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN))):
    c = get_or_404(db, Course, course_id)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(c, k, v)
    audit(db, user.id, "course.updated", "course", c.id, **{k: str(v) for k, v in changes.items()})
    db.commit()
    return c
