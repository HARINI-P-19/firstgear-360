from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import rules
from app.core.database import get_db
from app.core.deps import ANY, OFFICE, ensure_student_access, get_or_404, require_roles
from sqlalchemy import func
from app.models import Enrollment, Invoice, Payment, Refund, User
from app.models.enums import BALANCE_PURPOSES, PaymentMethod, PaymentPurpose
from app.services import billing, booking
from app.services.audit import audit, notify

router = APIRouter(tags=["payments & invoices"])


class PaymentIn(BaseModel):
    enrollment_id: int
    amount: Decimal = Field(gt=0, le=1_000_000, decimal_places=2)
    method: PaymentMethod
    purpose: PaymentPurpose = PaymentPurpose.COURSE_FEE
    reference: str | None = Field(default=None, pattern=r"^[A-Za-z0-9/_-]{3,64}$")


def pay_out(p: Payment, db: Session | None = None) -> dict:
    out = {"id": p.id, "enrollment_id": p.enrollment_id, "amount": p.amount, "method": p.method.value, "purpose": p.purpose.value,
           "reference": p.reference, "paid_at": p.paid_at, "invoice_id": p.invoice_id}
    if db is not None:
        e = db.get(Enrollment, p.enrollment_id)
        out["student_name"], out["student_id"], out["course"] = e.student.full_name, e.student_id, e.course.name
        out["refunded"] = db.scalar(select(func.coalesce(func.sum(Refund.amount), 0)).where(Refund.payment_id == p.id))
    return out


@router.post("/payments", status_code=201)
def record_payment(body: PaymentIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    """Partial payments allowed; overpayment rejected. Digital payments need a reference."""
    e = get_or_404(db, Enrollment, body.enrollment_id)
    if body.method != PaymentMethod.CASH and not body.reference:
        raise HTTPException(422, "Transaction reference required for UPI/card/bank payments")
    balance = booking.amount_billed(e) - booking.amount_paid(db, e.id)
    counts = body.purpose in BALANCE_PURPOSES  # test fees and licence assistance are separate charges
    if counts and body.amount > balance:
        raise HTTPException(422, f"Amount exceeds balance due (₹{balance})")
    p = Payment(**body.model_dump(), received_by=user.id)
    db.add(p)
    db.flush()
    audit(db, user.id, "payment.recorded", "payment", p.id, amount=str(body.amount), method=body.method.value)
    if e.student.user_id:
        notify(db, user_id=e.student.user_id, kind="PAYMENT_RECEIVED", title="Payment received",
               body=f"₹{body.amount} received ({body.purpose.value.replace('_', ' ').lower()})."
                    + (f" Course balance ₹{balance - body.amount}." if counts else ""), entity_type="payment", entity_id=p.id)
    db.commit()
    return {**pay_out(p, db), "balance_due": balance - body.amount if counts else balance}


@router.get("/payments")
def list_payments(enrollment_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    q = select(Payment).order_by(Payment.paid_at.desc())
    if enrollment_id:
        e = get_or_404(db, Enrollment, enrollment_id)
        ensure_student_access(db, user, e.student_id)
        q = q.where(Payment.enrollment_id == enrollment_id)
    elif user.role_name.value not in ("ADMIN", "STAFF"):
        raise HTTPException(422, "enrollment_id required")
    return [pay_out(p, db) for p in db.scalars(q.limit(500))]


def inv_out(i: Invoice, e: Enrollment) -> dict:
    return {"id": i.id, "invoice_no": i.invoice_no, "issued_at": i.issued_at, "enrollment_id": i.enrollment_id,
            "seller": {"name": rules.get("business_name"), "gstin": rules.get("business_gstin")},
            "buyer": {"name": e.student.full_name, "phone": e.student.phone, "address": e.student.address},
            "line_items": i.line_items, "taxable_value": i.taxable_value, "gst_rate_percent": i.gst_rate_percent,
            "cgst": i.cgst, "sgst": i.sgst, "total": i.total, "prices_include_gst": True}


@router.post("/enrollments/{enrollment_id}/invoice", status_code=201)
def create_invoice(enrollment_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    e = get_or_404(db, Enrollment, enrollment_id)
    i = billing.build_invoice(db, e)
    audit(db, user.id, "invoice.issued", "invoice", i.id, total=str(i.total))
    db.commit()
    return inv_out(i, e)


@router.get("/invoices")
def list_invoices(enrollment_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    e = get_or_404(db, Enrollment, enrollment_id)
    ensure_student_access(db, user, e.student_id)
    return [inv_out(i, e) for i in db.scalars(select(Invoice).where(Invoice.enrollment_id == e.id).order_by(Invoice.id.desc()))]
