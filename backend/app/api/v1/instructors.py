from datetime import date, time, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ADMIN, ANY, OFFICE, get_or_404, is_office, require_roles, student_of
from app.core.security import hash_password
from app.core.time import now_utc
from app.models import Instructor, InstructorLeaveRequest, InstructorPayment, Lesson, Role, Student, User, Vehicle
from app.models.enums import LessonStatus, RoleName
from app.schemas.common import InstructorOut, InstructorPublicOut, Lat, Lng, PersonName, Phone
from app.services.audit import audit

router = APIRouter(prefix="/instructors", tags=["instructors"])


class InstructorIn(BaseModel):
    full_name: PersonName
    phone: Phone
    licence_no: str | None = Field(default=None, pattern=r"^[A-Z0-9/-]{6,32}$")
    experience_years: int | None = Field(default=None, ge=0, le=60)
    can_teach_car: bool = True
    can_teach_scooter: bool = False
    accessibility_certified: bool = False
    sign_language_basic: bool = False
    shift_start: time = time(6, 0)
    shift_end: time = time(20, 0)
    per_lesson_pay: Decimal = Field(default=Decimal("150"), ge=0, le=10000)
    base_lat: Lat | None = None
    base_lng: Lng | None = None
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)

    @model_validator(mode="after")
    def check(self):
        if self.shift_end <= self.shift_start:
            raise ValueError("Shift end must be after shift start")
        if not (self.can_teach_car or self.can_teach_scooter):
            raise ValueError("Instructor must be qualified for at least one vehicle type")
        return self


class InstructorPatch(BaseModel):
    phone: Phone | None = None
    licence_no: str | None = Field(default=None, pattern=r"^[A-Z0-9/-]{6,32}$")
    experience_years: int | None = Field(default=None, ge=0, le=60)
    can_teach_car: bool | None = None
    can_teach_scooter: bool | None = None
    accessibility_certified: bool | None = None
    sign_language_basic: bool | None = None
    shift_start: time | None = None
    shift_end: time | None = None
    per_lesson_pay: Decimal | None = Field(default=None, ge=0, le=10000)


@router.get("")
def list_instructors(db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    """Management: every field. Instructors: colleagues' public card. Learners: only instructors they deal with,
    licence number masked, no pay."""
    rows = db.scalars(select(Instructor).order_by(Instructor.id)).all()
    if is_office(user):
        return [InstructorOut.model_validate(i) for i in rows]
    if user.role_name == RoleName.STUDENT:
        me = student_of(db, user)
        mine = set(db.scalars(select(Lesson.instructor_id).where(Lesson.student_id == (me.id if me else -1))))
        if me and me.preferred_instructor_id:
            mine.add(me.preferred_instructor_id)
        rows = [i for i in rows if i.id in mine]
    return [InstructorPublicOut.of(i) for i in rows]


@router.get("/{instructor_id}/overview")
def instructor_detail(instructor_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    """Management view of one instructor: workload, performance, leave history, students and vehicles."""
    from app.services import analytics_svc
    i = get_or_404(db, Instructor, instructor_id)
    leave = db.scalars(select(InstructorLeaveRequest).where(InstructorLeaveRequest.instructor_id == i.id)
                       .order_by(InstructorLeaveRequest.start_date.desc()).limit(20)).all()
    students = db.scalars(select(Student).where(Student.preferred_instructor_id == i.id).order_by(Student.full_name)).all()
    vehicles = db.scalars(select(Vehicle).where(Vehicle.assigned_instructor_id == i.id).order_by(Vehicle.code)).unique().all()
    return {"instructor": InstructorOut.model_validate(i), "performance": analytics_svc.instructor_performance(db, i.id),
            "leave": [{"id": r.id, "start_date": r.start_date, "end_date": r.end_date, "reason": r.reason, "status": r.status.value}
                      for r in leave],
            "assigned_students": [{"id": s.id, "full_name": s.full_name} for s in students],
            "assigned_vehicles": [{"id": v.id, "code": v.code, "registration_no": v.registration_no} for v in vehicles]}


@router.post("", response_model=InstructorOut, status_code=201)
def create_instructor(body: InstructorIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN))):
    data = body.model_dump(exclude={"email", "password"})
    i = Instructor(**data)
    if body.email:
        if not body.password:
            raise HTTPException(422, "Password required to create an instructor login")
        role = db.scalar(select(Role).where(Role.name == RoleName.INSTRUCTOR))
        u = User(email=body.email.lower(), full_name=body.full_name, password_hash=hash_password(body.password), role_id=role.id)
        db.add(u)
        db.flush()
        i.user_id = u.id
    db.add(i)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Instructor licence number or email already exists")
    audit(db, user.id, "instructor.created", "instructor", i.id)
    db.commit()
    return i


@router.patch("/{instructor_id}", response_model=InstructorOut)
def update_instructor(instructor_id: int, body: InstructorPatch, db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN))):
    i = get_or_404(db, Instructor, instructor_id)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(i, k, v)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        raise HTTPException(409, "That licence number is already recorded for another instructor")
    if i.shift_end <= i.shift_start:
        raise HTTPException(422, "Shift end must be after shift start")
    audit(db, user.id, "instructor.updated", "instructor", i.id, fields=list(changes))
    db.commit()
    return i


class PayrollIn(BaseModel):
    period_start: date
    period_end: date


@router.post("/payroll", status_code=201)
def generate_payroll(body: PayrollIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN))):
    """Instructor pay = completed lessons in the period x per-lesson pay."""
    if body.period_end < body.period_start:
        raise HTTPException(422, "Period end must be after start")
    out = []
    for i in db.scalars(select(Instructor)):
        n = db.scalar(select(func.count()).select_from(Lesson).where(
            Lesson.instructor_id == i.id, Lesson.status == LessonStatus.COMPLETED,
            func.date(Lesson.start_at) >= body.period_start, func.date(Lesson.start_at) <= body.period_end))
        p = db.scalar(select(InstructorPayment).where(InstructorPayment.instructor_id == i.id,
                                                      InstructorPayment.period_start == body.period_start))
        if p is None:
            p = InstructorPayment(instructor_id=i.id, period_start=body.period_start, period_end=body.period_end,
                                  lessons_count=n, amount=i.per_lesson_pay * n)
            db.add(p)
        elif p.paid_at is None:
            p.lessons_count, p.amount, p.period_end = n, i.per_lesson_pay * n, body.period_end
        out.append(p)
    db.flush()
    audit(db, user.id, "payroll.generated", "instructor_payment", None, period=str(body.period_start))
    db.commit()
    return [payroll_out(db, p) for p in out]


def payroll_out(db: Session, p: InstructorPayment) -> dict:
    i = db.get(Instructor, p.instructor_id)
    return {"id": p.id, "instructor_id": p.instructor_id, "instructor_name": i.full_name, "period_start": p.period_start,
            "period_end": p.period_end, "lessons_count": p.lessons_count, "amount": p.amount, "paid_at": p.paid_at}


@router.get("/payroll/list")
def list_payroll(db: Session = Depends(get_db), _: User = Depends(require_roles(*ADMIN))):
    return [payroll_out(db, p) for p in db.scalars(select(InstructorPayment).order_by(InstructorPayment.period_start.desc(), InstructorPayment.instructor_id))]


@router.post("/payroll/{payment_id}/mark-paid")
def mark_paid(payment_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN))):
    p = get_or_404(db, InstructorPayment, payment_id)
    if p.paid_at:
        raise HTTPException(409, "Already paid")
    p.paid_at = now_utc()
    audit(db, user.id, "payroll.paid", "instructor_payment", p.id, amount=str(p.amount))
    db.commit()
    return payroll_out(db, p)
