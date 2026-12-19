from datetime import datetime, timezone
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


def within_working_hours(start: datetime, end: datetime) -> bool:
    """Lesson must start at/after open_hour and end at/before close_hour, same local day."""
    s = get_settings()
    ls, le = to_local(start), to_local(end)
    if ls.date() != le.date() or end <= start:
        return False
    open_t = ls.replace(hour=s.open_hour, minute=0, second=0, microsecond=0)
    close_t = ls.replace(hour=s.close_hour, minute=0, second=0, microsecond=0)
    return open_t <= ls and le <= close_t
