from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.config import get_settings


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def local_tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def to_local(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(local_tz())


def today_local() -> date:
    return datetime.now(local_tz()).date()


def day_bounds(d: date) -> tuple[datetime, datetime]:
    start = datetime.combine(d, datetime.min.time(), local_tz())
    return start, start + timedelta(days=1)


def within_working_hours(start: datetime, end: datetime) -> bool:
    """Lesson must start at/after open_hour and end at/before close_hour, same local day (hours editable in Settings)."""
    from app.core import rules
    ls, le = to_local(start), to_local(end)
    if ls.date() != le.date() or end <= start:
        return False
    midnight = ls.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight + timedelta(hours=rules.get("open_hour")) <= ls and le <= midnight + timedelta(hours=rules.get("close_hour"))
