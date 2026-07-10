from __future__ import annotations

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Task, TaskStatus
from app.utils.datetime_utils import period_start


def report_tasks(session: Session, user_id: int, period: str) -> list[Task]:
    start = period_start(period)
    return list(session.scalars(select(Task).where(Task.user_id == user_id, Task.created_at >= start)).all())


def generate_text_report(session: Session, user_id: int, period: str) -> str:
    tasks = report_tasks(session, user_id, period)
    period_title = {"today": "сегодня", "week": "7 дней", "month": "месяц"}.get(period, "всё время")
    category = Counter(task.category for task in tasks).most_common(1)
    priority = Counter(task.priority.value for task in tasks).most_common(1)

    lines = [
        "<b>📊 Отчёт по задачам</b>",
        "",
        f"Период: {period_title}",
        "",
        f"Всего задач: <b>{len(tasks)}</b>",
        f"✅ Выполнено: <b>{sum(1 for task in tasks if task.status == TaskStatus.completed)}</b>",
        f"📌 Активные: <b>{sum(1 for task in tasks if task.status == TaskStatus.active)}</b>",
        f"⏰ Просроченные: <b>{sum(1 for task in tasks if task.status == TaskStatus.missed)}</b>",
        f"🔁 Перенесённые: <b>{sum(1 for task in tasks if task.postponed_count > 0)}</b>",
        f"❌ Отменённые: <b>{sum(1 for task in tasks if task.status == TaskStatus.cancelled)}</b>",
    ]
    if tasks:
        lines.extend(
            [
                "",
                f"Частая категория: <b>{category[0][0] if category else 'нет'}</b>",
                f"Частый приоритет: <b>{priority[0][0] if priority else 'нет'}</b>",
            ]
        )
    return "\n".join(lines)
