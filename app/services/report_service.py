from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import Task, TaskHistory, TaskStatus
from app.utils.datetime_utils import now_local

PERIOD_LABELS = {"today": "сегодня", "week": "7 дней", "month": "этот месяц"}


def period_bounds(now: datetime, period: str) -> tuple[datetime, datetime]:
    """Local calendar days, including today up to the current second."""
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "week":
        start -= timedelta(days=6)
    elif period == "month":
        start = start.replace(day=1)
    elif period != "today":
        raise ValueError("Unknown report period")
    return start, now.replace(microsecond=0) + timedelta(seconds=1)


def overdue_filter(now: datetime):
    return or_(
        Task.status == TaskStatus.missed,
        and_(Task.status == TaskStatus.active, Task.deadline_at <= now),
    )


def _server_bound(session: Session, local: datetime) -> datetime | str:
    # SQLite's CURRENT_TIMESTAMP has no fractional seconds. A bound ending
    # in '.000000' would exclude rows at the exact start of the day.
    utc = local.astimezone(UTC)
    if session.get_bind().dialect.name == "sqlite":
        return utc.strftime("%Y-%m-%d %H:%M:%S")
    return utc


def generate_text_report(session: Session, user_id: int, period: str) -> str:
    now = now_local()
    start, end = period_bounds(now, period)
    # On SQLite, server defaults are UTC while V3 saved user-entered and
    # completion times as local wall time. PostgreSQL retains the instant.
    utc_start, utc_end = _server_bound(session, start), _server_bound(session, end)
    done = and_(
        Task.status == TaskStatus.completed,
        Task.completed_at >= start,
        Task.completed_at < end,
    )
    tasks = session.execute(
        select(
            func.count().label("total"),
            func.count().filter(Task.created_at >= utc_start, Task.created_at < utc_end).label("created"),
            func.count().filter(done).label("completed"),
            func.count().filter(done, Task.deadline_at.is_not(None)).label("scheduled"),
            func.count().filter(done, Task.completed_at <= Task.deadline_at).label("on_time"),
            func.count().filter(Task.status.in_([TaskStatus.active, TaskStatus.missed])).label("open_count"),
            func.count().filter(overdue_filter(now)).label("overdue"),
        ).where(Task.user_id == user_id)
    ).one()
    events = session.execute(
        select(
            func.count().filter(TaskHistory.event_type == "postponed").label("postponed"),
            func.count().filter(TaskHistory.event_type == "cancelled").label("cancelled"),
        )
        .select_from(TaskHistory)
        .join(Task, Task.id == TaskHistory.task_id)
        .where(
            Task.user_id == user_id,
            TaskHistory.created_at >= utc_start,
            TaskHistory.created_at < utc_end,
            TaskHistory.event_type.in_(["postponed", "cancelled"]),
        )
    ).one()

    lines = [f"<b>Продуктивность · {PERIOD_LABELS[period]}</b>"]
    if not tasks.total:
        return "\n".join([*lines, "", "Всего задач · <b>0</b>", "Добавь первую задачу через /add."])

    if period != "today":
        lines.append(f"{start:%d.%m} – {now:%d.%m}")
    lines.extend(["", f"Выполнено · <b>{tasks.completed}</b>"])
    if tasks.scheduled:
        rate = tasks.on_time / tasks.scheduled
        lines.append(f"В срок · {tasks.on_time} из {tasks.scheduled} со сроком ({rate:.0%})")
    if period != "today":
        days = (now.date() - start.date()).days + 1
        lines.append(f"Завершений в день · {tasks.completed / days:.1f}".replace(".", ","))
    lines.extend(
        [
            f"Создано · {tasks.created}",
            f"Переносов · {events.postponed}",
            f"Отменено · {events.cancelled}",
            "",
            "<b>Сейчас</b>",
            f"Открыто · {tasks.open_count}, из них просрочено · {tasks.overdue}",
            f"Всего задач · {tasks.total}",
        ]
    )
    return "\n".join(lines)
