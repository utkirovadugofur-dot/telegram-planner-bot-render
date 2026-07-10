from __future__ import annotations

import tempfile
from collections import Counter
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Task, TaskStatus
from app.utils.datetime_utils import today_local


def generate_chart(session: Session, user_id: int, chart_type: str) -> Path | None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    tasks = list(session.scalars(select(Task).where(Task.user_id == user_id)).all())
    if not tasks:
        return None

    if chart_type == "status":
        data = Counter(task.status.value for task in tasks)
        title = "Задачи по статусам"
    elif chart_type == "category":
        data = Counter(task.category for task in tasks)
        title = "Задачи по категориям"
    elif chart_type == "priority":
        data = Counter(task.priority.value for task in tasks)
        title = "Задачи по приоритетам"
    elif chart_type == "daily":
        days = [today_local() - timedelta(days=offset) for offset in range(6, -1, -1)]
        data = {
            day.strftime("%d.%m"): sum(
                1
                for task in tasks
                if task.status == TaskStatus.completed and task.completed_at and task.completed_at.date() == day
            )
            for day in days
        }
        title = "Выполнено за последние 7 дней"
    else:
        return None

    if not data or sum(data.values()) == 0:
        return None

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(list(data.keys()), list(data.values()), color="#2d8cff")
    ax.set_title(title)
    ax.set_ylabel("Количество")
    ax.tick_params(axis="x", rotation=20)
    fig.tight_layout()

    path = Path(tempfile.gettempdir()) / f"planner_chart_{user_id}_{chart_type}.png"
    fig.savefig(path, dpi=140)
    plt.close(fig)
    return path
