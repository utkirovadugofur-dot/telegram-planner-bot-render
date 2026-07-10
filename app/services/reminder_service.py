from __future__ import annotations

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ReminderLog, Task, TaskStatus, User
from app.keyboards.task_keyboards import overdue_actions_kb
from app.services.task_service import TaskService
from app.utils.datetime_utils import format_dt, now_local
from app.utils.formatting import h


async def check_due_reminders(session: Session, bot: Bot, user_telegram_id: int | None = None) -> tuple[int, int]:
    now = now_local()
    stmt = select(Task).where(
        Task.status == TaskStatus.active,
        Task.reminder_at.is_not(None),
        Task.reminder_at <= now,
    )
    if user_telegram_id is not None:
        stmt = stmt.join(Task.user).where(User.telegram_id == user_telegram_id)

    checked = 0
    sent = 0
    for task in session.scalars(stmt).all():
        checked += 1
        already_sent = session.scalar(
            select(ReminderLog).where(
                ReminderLog.task_id == task.id,
                ReminderLog.reminder_type == "deadline_reminder",
            )
        )
        if already_sent:
            continue

        await bot.send_message(
            task.user.telegram_id,
            "<b>🔔 Напоминание</b>\n\n"
            f"📌 {h(task.title)}\n"
            f"🔥 Приоритет: {task.priority.value}\n"
            f"📅 Дедлайн: {format_dt(task.deadline_at)}",
        )
        session.add(ReminderLog(task_id=task.id, user_id=task.user_id, reminder_type="deadline_reminder"))
        session.commit()
        sent += 1
    return checked, sent


async def check_overdue_tasks(session: Session, bot: Bot, user_telegram_id: int | None = None) -> tuple[int, int]:
    now = now_local()
    stmt = select(Task).where(
        Task.status == TaskStatus.active,
        Task.deadline_at.is_not(None),
        Task.deadline_at <= now,
    )
    if user_telegram_id is not None:
        stmt = stmt.join(Task.user).where(User.telegram_id == user_telegram_id)

    checked = 0
    overdue = 0
    service = TaskService(session)
    for task in session.scalars(stmt).all():
        checked += 1
        service.mark_missed(task)
        await bot.send_message(
            task.user.telegram_id,
            "<b>⏰ Время по задаче вышло</b>\n\n"
            f"📌 {h(task.title)}\n"
            f"📅 Дедлайн был: {format_dt(task.deadline_at)}\n\n"
            "Ты закончил задачу?",
            reply_markup=overdue_actions_kb(task.id),
        )
        overdue += 1
    return checked, overdue
