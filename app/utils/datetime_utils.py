from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.config import get_settings


def tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def now_local() -> datetime:
    return datetime.now(tz()).replace(microsecond=0)


def today_local() -> date:
    return now_local().date()


def to_local(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=tz())
    return value.astimezone(tz())


def format_dt(value: datetime | None) -> str:
    local = to_local(value)
    return local.strftime("%Y-%m-%d %H:%M") if local else "нет"


def human_dt(value: datetime | None) -> str:
    local = to_local(value)
    if not local:
        return "без дедлайна"
    current = today_local()
    if local.date() == current:
        prefix = "сегодня"
    elif local.date() == current + timedelta(days=1):
        prefix = "завтра"
    else:
        prefix = local.strftime("%d.%m.%Y")
    return f"{prefix} {local.strftime('%H:%M')}"


def combine_deadline(raw_date: str, raw_time: str | None) -> datetime:
    selected = date.fromisoformat(raw_date)
    selected_time = time.fromisoformat(raw_time or "23:59")
    return datetime.combine(selected, selected_time, tzinfo=tz())


def relative_deadline(kind: str) -> date:
    current = today_local()
    if kind == "today":
        return current
    if kind == "tomorrow":
        return current + timedelta(days=1)
    return current + timedelta(days=7)


def reminder_time(deadline_at: datetime | None, option: str) -> datetime | None:
    if not deadline_at or option == "none":
        return None
    if option == "morning":
        return datetime.combine(deadline_at.date(), time(hour=8), tzinfo=tz())
    return deadline_at - timedelta(minutes=int(option))


def period_start(period: str) -> datetime:
    current = now_local()
    if period == "today":
        return datetime.combine(current.date(), time.min, tzinfo=tz())
    if period == "week":
        return current - timedelta(days=7)
    if period == "month":
        return current.replace(day=1, hour=0, minute=0, second=0)
    return datetime.min.replace(tzinfo=tz())
