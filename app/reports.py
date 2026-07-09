from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.storage import TaskStorage
from app.utils import h, today


def generate_report(storage: TaskStorage, user_id: int, start: date | None = None, end: date | None = None) -> str:
    tasks = storage.list_user_tasks(user_id)
    if start and end:
        tasks = [task for task in tasks if start <= date.fromisoformat(task["created_at"][:10]) <= end]

    total = len(tasks)
    active = count_status(tasks, "active")
    completed = count_status(tasks, "completed")
    missed = count_status(tasks, "missed")
    postponed = sum(1 for task in tasks if int(task.get("postponed_count", 0)) > 0)
    cancelled = count_status(tasks, "cancelled")
    current = today().isoformat()
    completed_today = sum(1 for task in tasks if (task.get("completed_at") or "").startswith(current))
    postponed_today = sum(
        1
        for task in tasks
        for event in task.get("history", [])
        if event.get("event") == "postponed" and str(event.get("at", "")).startswith(current)
    )

    lines = [
        "📊 Отчёт по задачам",
        "",
        f"Всего задач: {total}",
        f"Активные: {active}",
        f"Выполненные: {completed}",
        f"Просроченные: {missed}",
        f"Перенесённые: {postponed}",
        f"Отменённые: {cancelled}",
        "",
        f"Выполнено сегодня: {completed_today}",
        f"Перенесено сегодня: {postponed_today}",
    ]

    completed_tasks = [task for task in tasks if task.get("status") == "completed"][-5:]
    if completed_tasks:
        lines.extend(["", "Последние выполненные задачи:"])
        lines.extend(f"— {h(task['text'])}" for task in completed_tasks)

    return "\n".join(lines)


def generate_daily_report(storage: TaskStorage, user_id: int) -> str:
    current = today()
    return generate_report(storage, user_id, current, current)


def generate_weekly_report(storage: TaskStorage, user_id: int) -> str:
    current = today()
    return generate_report(storage, user_id, current - timedelta(days=6), current)


def generate_monthly_report(storage: TaskStorage, user_id: int) -> str:
    current = today()
    return generate_report(storage, user_id, current.replace(day=1), current)


def count_status(tasks: list[dict[str, Any]], status: str) -> int:
    return sum(1 for task in tasks if task.get("status") == status)
