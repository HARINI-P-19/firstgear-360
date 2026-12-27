from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import OFFICE, get_or_404, require_roles
from app.models import Course, Enquiry, User
from app.models.enums import EnquirySource, EnquiryStatus
from app.schemas.common import EnquiryOut, PersonName, Phone
from app.api.v1.students import StudentDetail, StudentIn, create_student, detail
from app.services.audit import audit

router = APIRouter(prefix="/enquiries", tags=["enquiries"])


class EnquiryIn(BaseModel):
    name: PersonName
    phone: Phone
    source: EnquirySource
    course_interest_id: int | None = None
    follow_up_on: date | None = None
    notes: str | None = Field(default=None, max_length=1000)


class EnquiryPatch(BaseModel):
    status: EnquiryStatus | None = None
    follow_up_on: date | None = None
    notes: str | None = Field(default=None, max_length=1000)
    course_interest_id: int | None = None


@router.post("", response_model=EnquiryOut, status_code=201)
def create(body: EnquiryIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    if body.course_interest_id and not db.get(Course, body.course_interest_id):
        raise HTTPException(422, "Course not found")
    open_dup = db.scalar(select(Enquiry).where(Enquiry.phone == body.phone,
                                               Enquiry.status.in_([EnquiryStatus.NEW, EnquiryStatus.CONTACTED, EnquiryStatus.FOLLOW_UP])))
    if open_dup:
        raise HTTPException(409, f"An open enquiry already exists for this phone (#{open_dup.id})")
    e = Enquiry(**body.model_dump(), handled_by=user.id)
    db.add(e)
    db.flush()
    audit(db, user.id, "enquiry.created", "enquiry", e.id, source=body.source.value)
    db.commit()
    return e


@router.get("")
def list_enquiries(status: EnquiryStatus | None = None, source: EnquirySource | None = None,
                   limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    stmt = select(Enquiry)
    if status:
        stmt = stmt.where(Enquiry.status == status)
    if source:
        stmt = stmt.where(Enquiry.source == source)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Enquiry.created_at.desc()).limit(limit)).all()
    return {"total": total, "items": [EnquiryOut.model_validate(r) for r in rows]}


@router.patch("/{enquiry_id}", response_model=EnquiryOut)
def update(enquiry_id: int, body: EnquiryPatch, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    e = get_or_404(db, Enquiry, enquiry_id)
    if body.status == EnquiryStatus.CONVERTED:
        raise HTTPException(422, "Use the convert endpoint to convert an enquiry into a student")
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(e, k, v)
    audit(db, user.id, "enquiry.updated", "enquiry", e.id, **{k: str(v) for k, v in changes.items()})
    db.commit()
    return e


@router.post("/{enquiry_id}/convert", response_model=StudentDetail, status_code=201)
def convert(enquiry_id: int, body: StudentIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    e = get_or_404(db, Enquiry, enquiry_id)
    if e.status == EnquiryStatus.CONVERTED:
        raise HTTPException(409, "Enquiry already converted")
    if e.converted_student_id:
        raise HTTPException(409, f"This request came from registered learner #{e.converted_student_id}: enrol them from their profile")
    s = create_student(db, body, user)
    e.status, e.converted_student_id = EnquiryStatus.CONVERTED, s.id
    audit(db, user.id, "enquiry.converted", "enquiry", e.id, student_id=s.id)
    db.commit()
    db.refresh(s)
    return detail(db, s)
