"""GST invoices. Course prices are treated as GST-INCLUSIVE consumer prices (documented assumption):
taxable = total / (1 + rate); CGST = SGST = (total - taxable) / 2 (intra-state supply). Rounded to paise."""
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Enrollment, Invoice
from app.services.booking import extra_lesson_price

P = Decimal("0.01")


def gst_split(total: Decimal, rate_percent: Decimal) -> dict:
    total = Decimal(total).quantize(P)
    taxable = (total / (1 + rate_percent / 100)).quantize(P, ROUND_HALF_UP)
    tax = total - taxable
    cgst = (tax / 2).quantize(P, ROUND_HALF_UP)
    return {"taxable_value": taxable, "cgst": cgst, "sgst": tax - cgst, "total": total}


def next_invoice_no(db: Session) -> str:
    year = datetime.now().year
    n = db.scalar(select(func.count()).select_from(Invoice).where(Invoice.invoice_no.like(f"FG/{year}/%"))) + 1
    return f"FG/{year}/{n:05d}"


def build_invoice(db: Session, enrollment: Enrollment) -> Invoice:
    rate = get_settings().gst_rate_percent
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
