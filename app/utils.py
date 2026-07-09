from __future__ import annotations

from datetime import date, datetime, time, timedelta
from html import escape
from typing import Any


TIME_OPTIONS = [f"{hour:02d}:00" for hour in range(8, 24)]


def h(value: Any) -> str:
    return escape(str(value), quote=False)


def today() -> date:
    return datetime.now().astimezone().date()


def now_dt() -> datetime:
    return datetime.now().astimezone().replace(microsecond=0)


def iso_date(value: date) -> str:
    return value.isoformat()


def deadline_datetime(task: dict[str, Any]) -> datetime | None:
    raw_date = task.get("deadline_date")
    if not raw_date:
        return None

    raw_time = task.get("deadline_time") or "23:59"
    deadline = datetime.fromisoformat(f"{raw_date}T{raw_time}:00")
    return deadline.replace(tzinfo=now_dt().tzinfo)


def is_overdue(task: dict[str, Any]) -> bool:
    deadline = deadline_datetime(task)
    return bool(deadline and deadline < now_dt() and task.get("status") == "active")


def human_deadline(task: dict[str, Any]) -> str:
    raw_date = task.get("deadline_date")
    raw_time = task.get("deadline_time")
    if not raw_date:
        return "без дедлайна"

    selected = date.fromisoformat(raw_date)
    current = today()
    if selected == current:
        label = "сегодня"
    elif selected == current + timedelta(days=1):
        label = "завтра"
    else:
        label = selected.strftime("%d.%m.%Y")

    return f"{label}, {raw_time}" if raw_time else f"{label}, без времени"


def relative_deadline_date(kind: str) -> date:
    current = today()
    if kind == "today":
        return current
    if kind == "tomorrow":
        return current + timedelta(days=1)
    if kind == "week":
        return current + timedelta(days=7)
    return current
