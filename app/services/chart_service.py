from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from io import BytesIO
from threading import Lock

from sqlalchemy import String, case, cast, func, select
from sqlalchemy.orm import Session

from app.db.models import Task, TaskStatus
from app.services.report_service import overdue_filter, period_bounds
from app.utils.constants import CATEGORIES, PRIORITIES
from app.utils.datetime_utils import now_local

STATUS_LABELS = {
    "active": "В работе",
    "missed": "Просрочено",
    "completed": "Выполнено",
    "postponed": "Перенесено",
    "cancelled": "Отменено",
    "draft": "Черновики",
}
CHART_TITLES = {
    "daily": "Выполнено за 7 дней",
    "status": "Все задачи по статусам",
    "category": "Все задачи по категориям",
    "priority": "Все задачи по приоритетам",
}
_render_lock = Lock()


@dataclass(frozen=True)
class Chart:
    title: str
    points: tuple[tuple[str, int], ...]

    def summary(self) -> str:
        rows = [f"{label} · {count}" for label, count in self.points]
        return "\n".join([f"<b>{self.title}</b>", "", *rows])

    def render_png(self) -> bytes:
        # Matplotlib has process-wide caches. Keep the lock away from the
        # event loop and never share a pyplot figure, file or DB session.
        with _render_lock:
            from matplotlib.figure import Figure

            fig = Figure(figsize=(6.2, 1.1 + 0.5 * len(self.points)), dpi=150, layout="constrained")
            fig.get_layout_engine().set(w_pad=0.18, h_pad=0.14)
            ax = fig.subplots()
            labels, counts = zip(*self.points)
            bars = ax.barh(labels, counts, height=0.62, color="#15649D")
            ax.set_ylim(len(labels) - 0.5, -0.5)
            ax.bar_label(bars, padding=6, fontsize=13, color="#142A3C")
            ax.set_xlim(0, max(counts) * 1.38)
            ax.set_xticks([])
            ax.tick_params(axis="y", length=0, pad=9, labelsize=12, colors="#142A3C")
            ax.spines[:].set_visible(False)
            fig.suptitle(self.title, x=0.03, ha="left", fontsize=16, weight="bold", color="#142A3C")
            with BytesIO() as output:
                fig.savefig(output, format="png")
                return output.getvalue()


def generate_chart(session: Session, user_id: int, chart_type: str) -> Chart | None:
    """Prepare a bounded series without moving SQLAlchemy objects across threads."""
    now = now_local()
    if chart_type == "daily":
        start, end = period_bounds(now, "week")
        days = [start + timedelta(days=i) for i in range(7)]
        counts = session.execute(
            select(
                *[
                    func.count().filter(
                        Task.completed_at >= day,
                        Task.completed_at < day + timedelta(days=1),
                    )
                    for day in days
                ]
            ).where(
                Task.user_id == user_id,
                Task.status == TaskStatus.completed,
                Task.completed_at >= start,
                Task.completed_at < end,
            )
        ).one()
        if not any(counts):
            return None
        points = tuple((day.strftime("%d.%m"), count) for day, count in zip(days, counts))
    else:
        if chart_type == "status":
            key = case((overdue_filter(now), "missed"), else_=cast(Task.status, String))
            labels = STATUS_LABELS
        elif chart_type == "priority":
            key = Task.priority
            labels = PRIORITIES
        elif chart_type == "category":
            key = case((Task.category.in_(CATEGORIES.keys()), Task.category), else_="other")
            labels = CATEGORIES
        else:
            return None
        totals = dict(
            session.execute(select(key, func.count()).where(Task.user_id == user_id).group_by(key)).all()
        )
        if not totals:
            return None
        # Use the same localised labels as the keyboard, without emoji glyphs.
        points = tuple(
            (label if label[0].isalpha() else label.split(" ", 1)[-1], totals[name])
            for name, label in labels.items()
            if name in totals
        )
    return Chart(CHART_TITLES[chart_type], points)
