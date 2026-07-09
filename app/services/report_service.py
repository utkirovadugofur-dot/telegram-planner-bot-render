from __future__ import annotations

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Task, TaskStatus
from app.utils.datetime_utils import period_start
from app.utils.formatting import h


def generate_text_report(session: Session, user_id: int, period: str) -> str:
    start = period_start(period)
    tasks = list(session.scalars(select(Task).where(Task.user_id == user_id, Task.created_at >= start)).all())
    all_tasks = list(session.scalars(select(Task).where(Task.user_id == user_id)).all()) if not tasks else tasks
    period_title = {"today": "сегодня", "week": "неделя", "month": "месяц"}.get(period, "всё время")
    source = tasks if tasks else all_tasks

    completed = [task for task in source if task.status == TaskStatus.completed]
    avg_minutes = 0
    completed_with_estimate = [task.estimated_minutes for task in completed if task.estimated_minutes]
    if completed_with_estimate:
        avg_minutes = int(sum(completed_with_estimate) / len(completed_with_estimate))

    category = Counter(task.category for task in source).most_common(1)
    priority = Counter(task.priority.value for task in source).most_common(1)
    last_completed = completed[-3:]

    lines = [
        "📊 Отчёт по задачам",
        "",
        f"Период: {period_title}",
        "",
        f"Всего задач: {len(source)}",
        f"✅ Выполнено: {sum(1 for task in source if task.status == TaskStatus.completed)}",
        f"📌 Активные: {sum(1 for task in source if task.status == TaskStatus.active)}",
        f"⏰ Просроченные: {sum(1 for task in source if task.status == TaskStatus.missed)}",
        f"🔁 Перенесённые: {sum(1 for task in source if task.postponed_count > 0)}",
        f"❌ Отменённые: {sum(1 for task in source if task.status == TaskStatus.cancelled)}",
        "",
        f"Среднее время выполнения: {avg_minutes} мин",
        f"Самая частая категория: {category[0][0] if category else 'нет'}",
        f"Самый частый приоритет: {priority[0][0] if priority else 'нет'}",
    ]
    if last_completed:
        lines.extend(["", "Последние выполненные:"])
        lines.extend(f"{index}. {h(task.title)}" for index, task in enumerate(last_completed, 1))
    return "\n".join(lines)
