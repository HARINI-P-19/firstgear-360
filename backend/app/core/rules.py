"""Business rules management can change at runtime (Settings & Administration).

Defaults come from env vars (app/core/config.py). A value saved in the app_settings table overrides the default.
Values are cached in-process for a few seconds; saving a value invalidates the cache immediately.
"""
import threading
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable

from app.core.config import get_settings

DOC_TYPES = ("AADHAAR", "PAN", "PASSPORT", "VOTER_ID", "ADDRESS_PROOF", "LEARNER_LICENCE", "DRIVING_LICENCE", "PHOTO",
             "MEDICAL_CERTIFICATE", "OTHER")


@dataclass(frozen=True)
class Rule:
    key: str
    label: str
    kind: str  # int | decimal | bool | str | doc_list
    group: str
    minimum: float | None = None
    maximum: float | None = None
    help: str = ""


RULES: list[Rule] = [
    Rule("late_cancel_hours", "Late-cancellation window (hours)", "int", "Lessons", 0, 72,
         "A learner cancelling closer to the lesson than this uses up the lesson."),
    Rule("open_hour", "School opens (hour)", "int", "Lessons", 0, 23),
    Rule("close_hour", "School closes (hour)", "int", "Lessons", 1, 24),
    Rule("extra_lesson_fee", "Extra lesson fee (INR)", "decimal", "Fees", 0, 50000,
         "Used when a course has no per-lesson price of its own."),
    Rule("gst_rate_percent", "GST rate (%)", "decimal", "Fees", 0, 28, "Course prices are treated as GST-inclusive."),
    Rule("business_name", "Business name on invoices", "str", "Fees"),
    Rule("business_gstin", "GSTIN on invoices", "str", "Fees"),
    Rule("sick_leave_counts_as_used", "Approved sick leave uses up the lesson", "bool", "Leave",
         help="Off: the lesson goes back to the learner's balance and they join the recovery queue."),
    Rule("sick_leave_requires_approval", "Sick leave needs office approval", "bool", "Leave",
         help="Off: requests are approved automatically and the slot is released at once."),
    Rule("offer_expiry_hours", "Replacement-slot offer expiry (hours)", "int", "Leave", 1, 72),
    Rule("offer_candidates", "Learners offered each released slot", "int", "Leave", 1, 10,
         "The first to accept books it; the others are withdrawn."),
    Rule("ll_validity_days", "Learner's licence validity (days)", "int", "Licences", 30, 730,
         "Confirm the current rule with your RTO."),
    Rule("ll_min_days_before_dl_test", "Days before a driving test is allowed", "int", "Licences", 0, 365),
    Rule("retest_wait_days", "Retest waiting period (days)", "int", "Licences", 0, 90),
    Rule("required_documents", "Documents required for licence courses", "doc_list", "Licences",
         help="Active learners on a licence course without these are flagged."),
    Rule("location_stale_seconds", "GPS signal counts as stale after (seconds)", "int", "Fleet", 30, 3600),
]
BY_KEY = {r.key: r for r in RULES}

_DEFAULT_DOCS = ["AADHAAR", "ADDRESS_PROOF", "PHOTO"]


def _default(key: str) -> Any:
    s = get_settings()
    if key == "required_documents":
        return list(_DEFAULT_DOCS)
    return getattr(s, key)


def _coerce(rule: Rule, value: Any) -> Any:
    if rule.kind == "int":
        v = int(value)
    elif rule.kind == "decimal":
        v = Decimal(str(value))
    elif rule.kind == "bool":
        if not isinstance(value, bool):
            raise ValueError(f"{rule.label} must be true or false")
        return value
    elif rule.kind == "doc_list":
        if not isinstance(value, list) or any(x not in DOC_TYPES for x in value):
            raise ValueError(f"{rule.label} must be a list of: {', '.join(DOC_TYPES)}")
        return sorted(set(value))
    else:
        v = str(value).strip()
        if not v or len(v) > 120:
            raise ValueError(f"{rule.label} must be 1-120 characters")
        return v
    if rule.minimum is not None and v < rule.minimum or rule.maximum is not None and v > rule.maximum:
        raise ValueError(f"{rule.label} must be between {rule.minimum:g} and {rule.maximum:g}")
    return v


def validate(key: str, value: Any) -> Any:
    if key not in BY_KEY:
        raise ValueError(f"Unknown setting {key}")
    return _coerce(BY_KEY[key], value)


_lock = threading.Lock()
_cache: dict[str, Any] = {}
_loaded_at = 0.0
TTL_S = 5.0
_loader: Callable[[], dict[str, Any]] | None = None


def _load_from_db() -> dict[str, Any]:
    from app.core.database import SessionLocal
    from app.models import AppSetting
    db = SessionLocal()
    try:
        return {s.key: s.value for s in db.query(AppSetting).all()}
    except Exception:  # table missing during first migration, or DB down: fall back to env defaults
        return {}
    finally:
        db.close()


def invalidate() -> None:
    global _loaded_at
    with _lock:
        _loaded_at = 0.0
        _cache.clear()


def overrides() -> dict[str, Any]:
    global _loaded_at, _cache
    with _lock:
        if time.monotonic() - _loaded_at > TTL_S:
            _cache = (_loader or _load_from_db)()
            _loaded_at = time.monotonic()
        return dict(_cache)


def get(key: str) -> Any:
    rule = BY_KEY[key]
    o = overrides()
    if key in o:
        try:
            return _coerce(rule, o[key])
        except (ValueError, TypeError, ArithmeticError):
            pass
    return _coerce(rule, _default(key)) if rule.kind != "bool" else bool(_default(key))


def snapshot() -> list[dict]:
    o = overrides()
    out = []
    for r in RULES:
        v = get(r.key)
        out.append({"key": r.key, "label": r.label, "group": r.group, "kind": r.kind, "value": float(v) if isinstance(v, Decimal) else v,
                    "default": float(_default(r.key)) if isinstance(_default(r.key), Decimal) else _default(r.key),
                    "overridden": r.key in o, "min": r.minimum, "max": r.maximum, "help": r.help,
                    "options": list(DOC_TYPES) if r.kind == "doc_list" else None})
    return out
