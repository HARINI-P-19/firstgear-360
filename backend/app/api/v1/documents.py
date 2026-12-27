import secrets
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import ANY, OFFICE, ensure_student_access, get_or_404, require_roles
from app.core.time import now_utc
from app.models import Document, Student, User
from app.models.enums import DocumentStatus, RoleName
from app.schemas.common import PersonName
from app.services import documents as doc_svc
from app.services.audit import audit

router = APIRouter(prefix="/documents", tags=["documents & AI form filling"])
DOC_TYPES = {"AADHAAR", "PAN", "PASSPORT", "VOTER_ID", "ADDRESS_PROOF", "LEARNER_LICENCE", "DRIVING_LICENCE", "PHOTO", "MEDICAL_CERTIFICATE", "OTHER"}


def doc_out(d: Document) -> dict:
    return {"id": d.id, "student_id": d.student_id, "doc_type": d.doc_type, "original_filename": d.original_filename,
            "mime_type": d.mime_type, "size_bytes": d.size_bytes, "status": d.status.value, "extraction": d.extraction,
            "extraction_engine": d.extraction_engine, "verified_data": d.verified_data, "verified_at": d.verified_at,
            "created_at": d.created_at}


def _upload_dir() -> Path:
    p = Path(get_settings().upload_dir)
    p.mkdir(parents=True, exist_ok=True)
    return p


async def _save(file: UploadFile, doc_type: str, student_id: int | None, db: Session, user: User) -> Document:
    if doc_type not in DOC_TYPES:
        raise HTTPException(422, f"doc_type must be one of {sorted(DOC_TYPES)}")
    if user.role_name == RoleName.INSTRUCTOR:
        raise HTTPException(403, "Instructors cannot upload identity documents")
    if user.role_name == RoleName.STUDENT:  # learners upload to their own record only
        from app.core.deps import student_of
        me = student_of(db, user)
        if me is None:
            raise HTTPException(403, "No student record linked to this login")
        student_id = student_id or me.id
    if student_id is not None:
        get_or_404(db, Student, student_id)
        ensure_student_access(db, user, student_id)
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File larger than {get_settings().max_upload_mb} MB")
    if len(data) < 100:
        raise HTTPException(422, "File is empty or too small")
    mime = doc_svc.sniff_mime(data[:16])
    if mime is None:
        raise HTTPException(415, "Only JPG, PNG or PDF files are accepted")
    stored = f"{secrets.token_hex(16)}{ {'image/jpeg': '.jpg', 'image/png': '.png', 'application/pdf': '.pdf'}[mime] }"
    (_upload_dir() / stored).write_bytes(data)
    d = Document(student_id=student_id, doc_type=doc_type, original_filename=Path(file.filename or "upload").name[:255],
                 stored_name=stored, mime_type=mime, size_bytes=len(data), sha256=doc_svc.sha256(data), uploaded_by=user.id)
    db.add(d)
    db.flush()
    audit(db, user.id, "document.uploaded", "document", d.id, doc_type=doc_type)  # never the content
    return d


@router.post("/upload", status_code=201)
async def upload(file: UploadFile = File(...), doc_type: str = Form(...), student_id: int | None = Form(None),
                 db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    d = await _save(file, doc_type, student_id, db, user)
    db.commit()
    return doc_out(d)


@router.post("/extract", status_code=201)
async def upload_and_extract(file: UploadFile = File(...), doc_type: str = Form("OTHER"), student_id: int | None = Form(None),
                             db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    """Smart form filling: upload -> OCR -> Gemma (local) -> grounded JSON for human verification."""
    d = await _save(file, doc_type, student_id, db, user)
    await run_in_threadpool(_extract, d)  # OCR + LLM can take seconds; keep the event loop free
    audit(db, user.id, "document.extracted", "document", d.id, engine=d.extraction_engine)
    db.commit()
    return doc_out(d)


def _extract(d: Document) -> None:
    res = doc_svc.extract(_upload_dir() / d.stored_name, d.mime_type)
    d.extraction, d.extraction_engine = res, res["engine"]
    d.status = DocumentStatus.EXTRACTED


@router.post("/{doc_id}/extract")
def re_extract(doc_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    d = get_or_404(db, Document, doc_id)
    if d.status == DocumentStatus.VERIFIED:
        raise HTTPException(409, "Already verified")
    _extract(d)
    audit(db, user.id, "document.extracted", "document", d.id, engine=d.extraction_engine)
    db.commit()
    return doc_out(d)


class VerifyIn(BaseModel):
    approve: bool
    full_name: PersonName | None = None
    date_of_birth: date | None = None
    address: str | None = Field(default=None, max_length=500)
    document_number: str | None = Field(default=None, max_length=40)
    apply_to_student: bool = Field(False, description="Copy the confirmed values onto the linked student record")


@router.post("/{doc_id}/verify")
def verify(doc_id: int, body: VerifyIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    """Human-in-the-loop confirmation. Only confirmed values are saved; nothing is submitted externally."""
    d = get_or_404(db, Document, doc_id)
    if not body.approve:
        d.status = DocumentStatus.REJECTED
    else:
        confirmed = body.model_dump(exclude={"approve", "apply_to_student"}, exclude_none=True, mode="json")
        d.verified_data, d.status = confirmed, DocumentStatus.VERIFIED
        if body.apply_to_student:
            if d.student_id is None:
                raise HTTPException(422, "Document is not linked to a student")
            s = db.get(Student, d.student_id)
            if body.date_of_birth:
                s.date_of_birth = body.date_of_birth
            if body.address:
                s.address = body.address
            if body.full_name:
                s.full_name = body.full_name
    d.verified_by, d.verified_at = user.id, now_utc()
    audit(db, user.id, "document.verified", "document", d.id, approved=body.approve, applied=body.apply_to_student)
    db.commit()
    return doc_out(d)


@router.get("")
def list_docs(student_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    q = select(Document).order_by(Document.id.desc())
    if user.role_name in (RoleName.STUDENT, RoleName.INSTRUCTOR):
        if student_id is None:
            raise HTTPException(422, "student_id required")
        if user.role_name == RoleName.INSTRUCTOR:
            raise HTTPException(403, "Instructors cannot view identity documents")
        ensure_student_access(db, user, student_id)
    if student_id is not None:
        q = q.where(Document.student_id == student_id)
    return [doc_out(d) for d in db.scalars(q.limit(200))]


@router.get("/{doc_id}/file")
def download(doc_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    d = get_or_404(db, Document, doc_id)
    if user.role_name == RoleName.INSTRUCTOR:
        raise HTTPException(403, "Instructors cannot view identity documents")
    if d.student_id:
        ensure_student_access(db, user, d.student_id)
    elif user.role_name == RoleName.STUDENT:
        raise HTTPException(403, "Not allowed")
    audit(db, user.id, "document.viewed", "document", d.id)
    db.commit()
    return FileResponse(_upload_dir() / d.stored_name, media_type=d.mime_type, filename=d.original_filename)
