"""Finance: refunds, running expenses, outstanding balances and the finance summary.
Every figure is computed from stored rows; maintenance costs stay in maintenance_records and are reported
separately from other expenses so nothing is counted twice."""
from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ADMIN, OFFICE, get_or_404, require_roles
from app.core.time import local_tz, today_local
from app.models import (Course, Enrollment, Expense, InstructorPayment, MaintenanceRecord, Payment, Refund, User, Vehicle)
from app.models.enums import EnrollmentStatus, ExpenseCategory, PaymentMethod
from app.services import booking
from app.services.audit import audit

router = APIRouter(tags=["finance"])


class RefundIn(BaseModel):
    payment_id: int
    amount: Decimal = Field(gt=0, le=1_000_000, decimal_places=2)
    method: PaymentMethod
    reason: str = Field(min_length=3, max_length=300)
    reference: str | None = Field(default=None, pattern=r"^[A-Za-z0-9/_-]{3,64}$")


def refund_out(r: Refund, db: Session) -> dict:
    p = db.get(Payment, r.payment_id)
    e = db.get(Enrollment, p.enrollment_id)
    return {"id": r.id, "payment_id": p.id, "student_name": e.student.full_name, "amount": r.amount, "method": r.method.value,
            "reason": r.reason, "reference": r.reference, "refunded_at": r.refunded_at}


@router.post("/refunds", status_code=201)
def create_refund(body: RefundIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN))):
    p = db.scalar(select(Payment).where(Payment.id == body.payment_id).with_for_update())
    if p is None:
        raise HTTPException(404, "Payment not found")
    if body.method != PaymentMethod.CASH and not body.reference:
        raise HTTPException(422, "Transaction reference required for UPI/card/bank refunds")
    already = db.scalar(select(func.coalesce(func.sum(Refund.amount), 0)).where(Refund.payment_id == p.id))
    if Decimal(already) + body.amount > p.amount:
        raise HTTPException(422, f"Refund exceeds the refundable amount (₹{p.amount - Decimal(already)})")
    r = Refund(**body.model_dump(), recorded_by=user.id)
    db.add(r)
    db.flush()
    audit(db, user.id, "refund.recorded", "refund", r.id, payment=p.id, amount=str(body.amount))
    db.commit()
    return refund_out(r, db)


@router.get("/refunds")
def list_refunds(db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    return [refund_out(r, db) for r in db.scalars(select(Refund).order_by(Refund.refunded_at.desc()).limit(300))]


class ExpenseIn(BaseModel):
    category: ExpenseCategory
    amount: Decimal = Field(gt=0, le=10_000_000, decimal_places=2)
    spent_on: date
    description: str = Field(min_length=3, max_length=300)
    vehicle_id: int | None = None
    litres: Decimal | None = Field(default=None, gt=0, le=500)
    odometer_km: int | None = Field(default=None, ge=0)
    reference: str | None = Field(default=None, max_length=64)


def expense_out(x: Expense, codes: dict[int, str]) -> dict:
    return {"id": x.id, "category": x.category.value, "amount": x.amount, "spent_on": x.spent_on, "description": x.description,
            "vehicle_id": x.vehicle_id, "vehicle_code": codes.get(x.vehicle_id), "litres": x.litres, "odometer_km": x.odometer_km,
            "reference": x.reference, "created_at": x.created_at}


@router.post("/expenses", status_code=201)
def create_expense(body: ExpenseIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    if body.spent_on > today_local():
        raise HTTPException(422, "Expense date cannot be in the future")
    if body.vehicle_id:
        v = get_or_404(db, Vehicle, body.vehicle_id)
        if body.odometer_km and body.odometer_km > v.odometer_km:
            v.odometer_km = body.odometer_km
    if body.litres and body.category != ExpenseCategory.FUEL:
        raise HTTPException(422, "Litres apply to fuel expenses only")
    x = Expense(**body.model_dump(), recorded_by=user.id)
    db.add(x)
    db.flush()
    audit(db, user.id, "expense.recorded", "expense", x.id, category=body.category.value, amount=str(body.amount))
    db.commit()
    return expense_out(x, {v.id: v.code for v in db.scalars(select(Vehicle)).unique()})


@router.get("/expenses")
def list_expenses(category: ExpenseCategory | None = None, vehicle_id: int | None = None, days: int = Query(180, ge=1, le=3650),
                  db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    q = select(Expense).where(Expense.spent_on >= today_local() - timedelta(days=days))
    if category:
        q = q.where(Expense.category == category)
    if vehicle_id:
        q = q.where(Expense.vehicle_id == vehicle_id)
    codes = {v.id: v.code for v in db.scalars(select(Vehicle)).unique()}
    return [expense_out(x, codes) for x in db.scalars(q.order_by(Expense.spent_on.desc(), Expense.id.desc()).limit(500))]


@router.get("/finance/outstanding")
def outstanding(db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    rows = []
    for e in db.scalars(select(Enrollment).where(Enrollment.status == EnrollmentStatus.ACTIVE)):
        billed, paid = booking.amount_billed(e), booking.amount_paid(db, e.id)
        if billed - paid > 0:
            rows.append({"enrollment_id": e.id, "student_id": e.student_id, "student_name": e.student.full_name, "phone": e.student.phone,
                         "course": e.course.name, "billed": billed, "paid": paid, "balance": billed - paid, "enrolled_on": e.enrolled_on})
    rows.sort(key=lambda r: r["balance"], reverse=True)
    return rows


def _range(date_from: date | None, date_to: date | None) -> tuple[date, date, datetime, datetime]:
    t = today_local()
    d1 = date_to or t
    d0 = date_from or d1.replace(day=1)
    if d0 > d1:
        raise HTTPException(422, "Start date must be before end date")
    tz = local_tz()
    return d0, d1, datetime.combine(d0, datetime.min.time(), tz), datetime.combine(d1 + timedelta(days=1), datetime.min.time(), tz)


@router.get("/finance/summary")
def finance_summary(date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db),
                    _: User = Depends(require_roles(*OFFICE))):
    """Income, refunds and costs for a period (default: this month to date). Amounts are GST-inclusive as collected."""
    d0, d1, t0, t1 = _range(date_from, date_to)

    def money(v) -> float:
        return float(v or 0)

    by_purpose = {p.value: money(a) for p, a in db.execute(select(Payment.purpose, func.sum(Payment.amount))
                                                           .where(Payment.paid_at >= t0, Payment.paid_at < t1).group_by(Payment.purpose))}
    by_method = {m.value: money(a) for m, a in db.execute(select(Payment.method, func.sum(Payment.amount))
                                                          .where(Payment.paid_at >= t0, Payment.paid_at < t1).group_by(Payment.method))}
    by_course = [{"course": c, "amount": money(a)} for c, a in db.execute(
        select(Course.name, func.sum(Payment.amount)).join(Enrollment, Enrollment.id == Payment.enrollment_id)
        .join(Course, Course.id == Enrollment.course_id).where(Payment.paid_at >= t0, Payment.paid_at < t1)
        .group_by(Course.name).order_by(func.sum(Payment.amount).desc()))]
    refunds = money(db.scalar(select(func.sum(Refund.amount)).where(Refund.refunded_at >= t0, Refund.refunded_at < t1)))
    expenses = {c.value: money(a) for c, a in db.execute(select(Expense.category, func.sum(Expense.amount))
                                                         .where(Expense.spent_on >= d0, Expense.spent_on <= d1).group_by(Expense.category))}
    maint = {k.value: money(a) for k, a in db.execute(select(MaintenanceRecord.kind, func.sum(MaintenanceRecord.cost))
                                                      .where(MaintenanceRecord.occurred_at >= t0, MaintenanceRecord.occurred_at < t1)
                                                      .group_by(MaintenanceRecord.kind))}
    pay_paid = money(db.scalar(select(func.sum(InstructorPayment.amount)).where(InstructorPayment.paid_at >= t0, InstructorPayment.paid_at < t1)))
    pay_due = money(db.scalar(select(func.sum(InstructorPayment.amount)).where(InstructorPayment.paid_at.is_(None))))
    income = sum(by_purpose.values())
    costs = sum(expenses.values()) + sum(maint.values()) + pay_paid
    return {"period": {"from": d0, "to": d1}, "income_total": income, "income_by_purpose": by_purpose, "income_by_method": by_method,
            "income_by_course": by_course, "refunds_total": refunds, "net_income": income - refunds, "expenses_by_category": expenses,
            "maintenance_by_kind": maint, "instructor_pay_paid": pay_paid, "instructor_pay_unpaid": pay_due, "costs_total": costs,
            "operating_result": income - refunds - costs,
            "notes": "Cash basis: income when received, costs when incurred. Maintenance costs come from the maintenance register; "
                     "fuel and other running costs from expenses. Unpaid instructor pay is shown but not counted as a cost yet."}
