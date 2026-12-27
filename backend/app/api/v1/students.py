from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import rules
from app.core.database import get_db
from app.core.deps import (ANY, OFFICE, TEACHING, ensure_student_access, get_or_404, instructor_of, require_roles, student_of,
                           taught_students_stmt)
from app.core.security import hash_password
from app.models import Course, Enrollment, Instructor, Role, Student, User
from app.models.enums import EnrollmentStatus, RoleName
from app.schemas.common import Lat, Lng, PersonName, Phone, StudentOut
from app.services import booking, licences
from app.services.audit import audit, notify

router = APIRouter(tags=["students"])
MIN_AGE = 18


class StudentIn(BaseModel):
    full_name: PersonName
    phone: Phone
    email: EmailStr | None = None
    date_of_birth: date
    address: str | None = Field(default=None, max_length=500)
    pickup_lat: Lat | None = None
    pickup_lng: Lng | None = None
    needs_pickup: bool = False
    preferred_instructor_id: int | None = None
    preferred_start_hour: int | None = Field(default=None, ge=6, le=19)
    create_login: bool = False
    password: str | None = Field(default=None, min_length=8, max_length=128)
    course_id: int | None = None  # enrol immediately

    @field_validator("date_of_birth")
    @classmethod
    def dob(cls, v: date) -> date:
        today = date.today()
        if v >= today:
            raise ValueError("Date of birth must be in the past")
        age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
        if age < 16:
            raise ValueError("Learner must be at least 16 years old")
        if age > 100:
            raise ValueError("Please check the date of birth")
        return v


class StudentPatch(BaseModel):
    phone: Phone | None = None
    email: EmailStr | None = None
    address: str | None = Field(default=None, max_length=500)
    pickup_lat: Lat | None = None
    pickup_lng: Lng | None = None
    needs_pickup: bool | None = None
    preferred_instructor_id: int | None = None
    preferred_start_hour: int | None = Field(default=None, ge=6, le=19)


class EnrollIn(BaseModel):
    course_id: int
    lessons: int | None = Field(default=None, ge=1, le=50, description="Refresher: number of lessons purchased")


class EnrollmentOut(BaseModel):
    id: int
    student_id: int
    course_id: int
    course_name: str
    course_code: str
    vehicle_type: str
    status: str
    enrolled_on: date
    lessons_included: int
    extra_lessons_purchased: int
    lessons_used: int
    lessons_remaining: int
    lessons_completed: int
    lessons_scheduled: int
    late_cancelled: int
    amount_billed: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    learner_licence_no: str | None
    learner_licence_issued_on: date | None
    learner_licence_expires_on: date | None
    driving_licence_no: str | None


def enrollment_out(db: Session, e: Enrollment) -> EnrollmentOut:
    c = booking.lesson_countdown(db, e)
    billed, paid = booking.amount_billed(e), booking.amount_paid(db, e.id)
    return EnrollmentOut(id=e.id, student_id=e.student_id, course_id=e.course_id, course_name=e.course.name, course_code=e.course.code,
                         vehicle_type=e.course.vehicle_type.value, status=e.status.value, enrolled_on=e.enrolled_on,
                         lessons_included=e.lessons_included, extra_lessons_purchased=e.extra_lessons_purchased,
                         lessons_used=c.used, lessons_remaining=c.remaining, lessons_completed=c.completed,
                         lessons_scheduled=c.scheduled, late_cancelled=c.late_cancelled, amount_billed=billed,
                         amount_paid=paid, balance_due=billed - paid, learner_licence_no=e.learner_licence_no,
                         learner_licence_issued_on=e.learner_licence_issued_on,
                         learner_licence_expires_on=e.learner_licence_expires_on, driving_licence_no=e.driving_licence_no)


class StudentDetail(StudentOut):
    enrollments: list[EnrollmentOut]
    has_accessibility_profile: bool


def enroll(db: Session, student: Student, course: Course, lessons: int | None, actor_id: int | None) -> Enrollment:
    if not course.is_active:
        raise HTTPException(422, "Course is not active")
    if course.lesson_count == 0:  # pay-per-lesson (refresher)
        n = lessons or 1
        fee = (course.per_lesson_price or course.price) * n
    else:
        n, fee = course.lesson_count, course.price
    existing = db.scalar(select(Enrollment).where(Enrollment.student_id == student.id, Enrollment.course_id == course.id,
                                                  Enrollment.status == EnrollmentStatus.ACTIVE))
    if existing:
        raise HTTPException(409, f"Student already has an active {course.name} enrollment")
    if course.discount_percent:  # configured course discount, applied once at enrolment
        fee = (fee * (100 - course.discount_percent) / 100).quantize(Decimal("0.01"))
    e = Enrollment(student_id=student.id, course_id=course.id, lessons_included=n, fee_total=fee)
    db.add(e)
    db.flush()
    audit(db, actor_id, "enrollment.created", "enrollment", e.id, course=course.code, fee=str(fee))
    return e


def create_student(db: Session, body: StudentIn, actor: User | None) -> Student:
    if body.preferred_instructor_id and not db.get(Instructor, body.preferred_instructor_id):
        raise HTTPException(422, "Preferred instructor not found")
    if (body.pickup_lat is None) != (body.pickup_lng is None):
        raise HTTPException(422, "Provide both pickup latitude and longitude")
    if body.needs_pickup and body.pickup_lat is None:
        raise HTTPException(422, "Pickup location required when home pickup is requested")
    dup = db.scalar(select(Student).where(Student.phone == body.phone, Student.full_name.ilike(body.full_name)))
    if dup:
        raise HTTPException(409, f"Student already registered (#{dup.id})")
    data = body.model_dump(exclude={"create_login", "password", "course_id"})
    s = Student(**data)
    if body.create_login:
        if not body.email or not body.password:
            raise HTTPException(422, "Email and password are required to create a student login")
        role = db.scalar(select(Role).where(Role.name == RoleName.STUDENT))
        u = User(email=body.email.lower(), full_name=body.full_name, password_hash=hash_password(body.password), role_id=role.id)
        db.add(u)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "A user with this email already exists")
        s.user_id = u.id
    db.add(s)
    db.flush()
    audit(db, actor.id if actor else None, "student.registered", "student", s.id)
    if body.course_id:
        enroll(db, s, get_or_404(db, Course, body.course_id), None, actor.id if actor else None)
    notify(db, role="STAFF", kind="STUDENT_REGISTERED", title="New student registered", body=f"{s.full_name} registered",
           entity_type="student", entity_id=s.id)
    return s


def detail(db: Session, s: Student) -> StudentDetail:
    from app.models import AccessibilityProfile
    has_ap = db.scalar(select(func.count()).select_from(AccessibilityProfile).where(AccessibilityProfile.student_id == s.id)) > 0
    return StudentDetail(**StudentOut.model_validate(s).model_dump(),
                         enrollments=[enrollment_out(db, e) for e in s.enrollments], has_accessibility_profile=has_ap)


@router.post("/students", response_model=StudentDetail, status_code=201)
def register_student(body: StudentIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    s = create_student(db, body, user)
    db.commit()
    db.refresh(s)
    return detail(db, s)


@router.get("/students")
def list_students(q: str | None = Query(default=None, max_length=60), limit: int = Query(50, ge=1, le=200),
                  offset: int = Query(0, ge=0), db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    stmt = select(Student)
    if user.role_name == RoleName.INSTRUCTOR:  # only learners this instructor teaches or is assigned to
        me = instructor_of(db, user)
        stmt = stmt.where(Student.id.in_(taught_students_stmt(me.id if me else -1)))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Student.full_name.ilike(like), Student.phone.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Student.id.desc()).limit(limit).offset(offset)).all()
    items = []
    for s in rows:
        e = s.enrollments[-1] if s.enrollments else None
        items.append({**StudentOut.model_validate(s).model_dump(mode="json"),
                      "current_course": e.course.name if e else None,
                      "lessons_remaining": booking.lesson_countdown(db, e).remaining if e else None})
    return {"total": total, "items": items}


@router.get("/students/me", response_model=StudentDetail)
def my_profile(db: Session = Depends(get_db), user: User = Depends(require_roles(RoleName.STUDENT))):
    s = student_of(db, user)
    if s is None:
        raise HTTPException(404, "No student record linked to this login")
    return detail(db, s)


@router.get("/students/{student_id}", response_model=StudentDetail)
def get_student(student_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    ensure_student_access(db, user, student_id)
    return detail(db, get_or_404(db, Student, student_id))


@router.patch("/students/{student_id}", response_model=StudentDetail)
def update_student(student_id: int, body: StudentPatch, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    ensure_student_access(db, user, student_id)
    if user.role_name == RoleName.INSTRUCTOR:
        raise HTTPException(403, "Instructors cannot edit student details")
    s = get_or_404(db, Student, student_id)
    changes = body.model_dump(exclude_unset=True)
    if user.role_name == RoleName.STUDENT and "preferred_instructor_id" in changes:
        raise HTTPException(403, "Your instructor is assigned by the office")
    if changes.get("preferred_instructor_id") is not None and not db.get(Instructor, changes["preferred_instructor_id"]):
        raise HTTPException(422, "Instructor not found")
    if changes.get("needs_pickup") and (changes.get("pickup_lat", s.pickup_lat) is None):
        raise HTTPException(422, "Set a pickup location before turning on home pickup")
    for k, v in changes.items():
        setattr(s, k, v)
    audit(db, user.id, "student.updated", "student", s.id, fields=list(changes))
    db.commit()
    return detail(db, s)


@router.post("/students/{student_id}/enrollments", response_model=EnrollmentOut, status_code=201)
def enroll_student(student_id: int, body: EnrollIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    s = get_or_404(db, Student, student_id)
    e = enroll(db, s, get_or_404(db, Course, body.course_id), body.lessons, user.id)
    from app.models import Enquiry
    from app.models.enums import EnquiryStatus
    for q in db.scalars(select(Enquiry).where(Enquiry.converted_student_id == s.id, Enquiry.course_interest_id == body.course_id,
                                              Enquiry.status.in_([EnquiryStatus.NEW, EnquiryStatus.CONTACTED, EnquiryStatus.FOLLOW_UP]))):
        q.status = EnquiryStatus.CONVERTED  # the learner's portal request is fulfilled
    if s.user_id:
        notify(db, user_id=s.user_id, kind="ENROLLED", title="Enrolment confirmed", body=f"You are enrolled in {e.course.name}",
               entity_type="enrollment", entity_id=e.id)
    db.commit()
    return enrollment_out(db, e)


@router.get("/enrollments/{enrollment_id}", response_model=EnrollmentOut)
def get_enrollment(enrollment_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    e = get_or_404(db, Enrollment, enrollment_id)
    ensure_student_access(db, user, e.student_id)
    return enrollment_out(db, e)


class ExtraLessonsIn(BaseModel):
    count: int = Field(ge=1, le=20)


@router.post("/enrollments/{enrollment_id}/extra-lessons", response_model=EnrollmentOut)
def buy_extra(enrollment_id: int, body: ExtraLessonsIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    e = get_or_404(db, Enrollment, enrollment_id)
    e.extra_lessons_purchased += body.count
    audit(db, user.id, "enrollment.extra_lessons", "enrollment", e.id, count=body.count,
          unit_price=str(booking.extra_lesson_price(e.course)))
    db.commit()
    return enrollment_out(db, e)


class LicenceIn(BaseModel):
    learner_licence_no: str | None = Field(default=None, pattern=r"^[A-Z0-9/-]{6,32}$")
    learner_licence_issued_on: date | None = None
    driving_licence_no: str | None = Field(default=None, pattern=r"^[A-Z0-9/-]{6,32}$")


@router.patch("/enrollments/{enrollment_id}/licence", response_model=EnrollmentOut)
def update_licence(enrollment_id: int, body: LicenceIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    from datetime import timedelta
    e = get_or_404(db, Enrollment, enrollment_id)
    if body.learner_licence_issued_on and body.learner_licence_issued_on > date.today():
        raise HTTPException(422, "Issue date cannot be in the future")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(e, k, v)
    if e.learner_licence_issued_on:
        e.learner_licence_expires_on = e.learner_licence_issued_on + timedelta(days=rules.get("ll_validity_days"))
    licences.sync_from_enrollment(db, e, user.id)
    audit(db, user.id, "enrollment.licence_updated", "enrollment", e.id)
    db.commit()
    return enrollment_out(db, e)


@router.get("/licences/tracker")
def licence_tracker(db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    """Learner's licence deadlines: expiry and earliest driving-test date (configurable rules)."""
    from datetime import timedelta
    from app.core.time import today_local
    today = today_local()
    rows = db.scalars(select(Enrollment).where(Enrollment.status == EnrollmentStatus.ACTIVE)).all()
    out = []
    for e in rows:
        if not e.course.includes_licence and not e.learner_licence_no:
            continue
        item = {"enrollment_id": e.id, "student_id": e.student_id, "student_name": e.student.full_name, "course": e.course.name,
                "learner_licence_no": e.learner_licence_no, "issued_on": e.learner_licence_issued_on,
                "expires_on": e.learner_licence_expires_on, "driving_licence_no": e.driving_licence_no}
        if e.driving_licence_no:
            item["stage"], item["alert"] = "LICENSED", None
        elif not e.learner_licence_issued_on:
            item["stage"], item["alert"] = "LL_PENDING", "Learner's licence not yet issued"
        else:
            eligible = e.learner_licence_issued_on + timedelta(days=rules.get("ll_min_days_before_dl_test"))
            days_left = (e.learner_licence_expires_on - today).days
            item["dl_test_eligible_on"] = eligible
            item["days_to_expiry"] = days_left
            item["stage"] = "DL_TEST_ELIGIBLE" if today >= eligible else "LL_ACTIVE"
            item["alert"] = ("LL EXPIRED" if days_left < 0 else f"LL expires in {days_left} days" if days_left <= 30 else None)
        out.append(item)
    out.sort(key=lambda r: (r.get("alert") is None, r.get("days_to_expiry", 9999)))
    return out


@router.get("/enrollments")
def list_enrollments(active_only: bool = True, vehicle_type: str | None = None, db: Session = Depends(get_db),
                     user: User = Depends(require_roles(*TEACHING))):
    q = select(Enrollment).order_by(Enrollment.id)
    if user.role_name == RoleName.INSTRUCTOR:
        me = instructor_of(db, user)
        q = q.where(Enrollment.student_id.in_(taught_students_stmt(me.id if me else -1)))
    if active_only:
        q = q.where(Enrollment.status == EnrollmentStatus.ACTIVE)
    out = []
    for e in db.scalars(q):
        if vehicle_type and e.course.vehicle_type.value != vehicle_type:
            continue
        c = booking.lesson_countdown(db, e)
        out.append({"id": e.id, "student_id": e.student_id, "student_name": e.student.full_name, "course": e.course.name,
                    "vehicle_type": e.course.vehicle_type.value, "lesson_minutes": e.course.lesson_minutes,
                    "lessons_remaining": c.remaining, "lessons_scheduled": c.scheduled, "needs_pickup": e.student.needs_pickup})
    return out
