"""GST invoices. Numbers come from an atomic per-financial-year counter (FG/2026-27/00001), so two invoices
issued at the same moment can never share a number. Course prices are treated as GST-INCLUSIVE consumer prices (documented assumption):
taxable = total / (1 + rate); CGST = SGST = (total - taxable) / 2 (intra-state supply). Rounded to paise."""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core import rules
from app.core.time import today_local
from app.models import Enrollment, Invoice, InvoiceCounter
from app.services.booking import extra_lesson_price

P = Decimal("0.01")


def gst_split(total: Decimal, rate_percent: Decimal) -> dict:
    total = Decimal(total).quantize(P)
    taxable = (total / (1 + rate_percent / 100)).quantize(P, ROUND_HALF_UP)
    tax = total - taxable
    cgst = (tax / 2).quantize(P, ROUND_HALF_UP)
    return {"taxable_value": taxable, "cgst": cgst, "sgst": tax - cgst, "total": total}


def financial_year(d: date) -> str:
    """Indian financial year, April to March: 2026-04-01 .. 2027-03-31 -> '2026-27'."""
    y = d.year if d.month >= 4 else d.year - 1
    return f"{y}-{str(y + 1)[-2:]}"


def next_invoice_no(db: Session) -> str:
    fy = financial_year(today_local())
    stmt = insert(InvoiceCounter).values(financial_year=fy, last_no=1).on_conflict_do_update(
        index_elements=[InvoiceCounter.financial_year], set_={"last_no": InvoiceCounter.last_no + 1}).returning(InvoiceCounter.last_no)
    n = db.execute(stmt).scalar_one()
    return f"FG/{fy}/{n:05d}"


def build_invoice(db: Session, enrollment: Enrollment) -> Invoice:
    rate = rules.get("gst_rate_percent")
    items = [{"description": f"{enrollment.course.name} ({enrollment.lessons_included} lessons)", "qty": 1,
              "amount": str(Decimal(enrollment.fee_total).quantize(P))}]
    if enrollment.extra_lessons_purchased:
        unit = extra_lesson_price(enrollment.course)
        items.append({"description": "Additional lessons", "qty": enrollment.extra_lessons_purchased,
                      "unit_price": str(unit), "amount": str((unit * enrollment.extra_lessons_purchased).quantize(P))})
    total = sum(Decimal(i["amount"]) for i in items)
    split = gst_split(total, rate)
    inv = Invoice(invoice_no=next_invoice_no(db), enrollment_id=enrollment.id, line_items=items, gst_rate_percent=rate, **split)
    db.add(inv)
    db.flush()
    return inv
