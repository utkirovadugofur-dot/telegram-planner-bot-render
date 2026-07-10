from __future__ import annotations

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import PlanCheckLog, User
from app.keyboards.task_keyboards import hourly_check_kb
from app.services.reminder_service import check_due_reminders, check_overdue_tasks
from app.services.task_service import TaskService
from app.utils.datetime_utils import now_local
from app.utils.telegram import render_window_to_user


async def run_interaction_checks(session: Session, bot: Bot, telegram_id: int) -> dict[str, int]:
    checked_reminders, sent_reminders = await check_due_reminders(session, bot, telegram_id)
    checked_overdue, overdue_tasks = await check_overdue_tasks(session, bot, telegram_id)
    return {
        "checked_tasks": checked_reminders + checked_overdue,
        "sent_reminders": sent_reminders,
        "sent_plan_checks": 0,
        "overdue_tasks": overdue_tasks,
    }


async def run_hourly_check(session: Session, bot: Bot) -> dict[str, int]:
    checked_reminders, sent_reminders = await check_due_reminders(session, bot)
    checked_overdue, overdue_tasks = await check_overdue_tasks(session, bot)
    sent_plan_checks = 0
    now = now_local()

    if not 8 <= now.hour <= 22:
        return {
            "checked_tasks": checked_reminders + checked_overdue,
            "sent_reminders": sent_reminders,
            "sent_plan_checks": 0,
            "overdue_tasks": overdue_tasks,
        }

    hour_key = now.strftime("%Y-%m-%d %H")
    task_service = TaskService(session)
    for user in session.scalars(select(User)).all():
        exists = session.scalar(
            select(PlanCheckLog).where(
                PlanCheckLog.user_id == user.id,
                PlanCheckLog.check_type == hour_key,
            )
        )
        if exists:
            continue
        state = task_service.get_state(user)
        if state and state[0] not in {None, "idle"}:
            await bot.send_message(user.telegram_id, "🕐 Есть новые планы? Закончи текущий ввод, потом добавь их через /add.")
        else:
            await render_window_to_user(
                bot,
                task_service,
                user,
                "<b>🕐 Проверка планов</b>\n\nЕсть новые планы, которые нужно зафиксировать?",
                reply_markup=hourly_check_kb(),
            )
        session.add(PlanCheckLog(user_id=user.id, check_type=hour_key))
        session.commit()
        sent_plan_checks += 1

    return {
        "checked_tasks": checked_reminders + checked_overdue,
        "sent_reminders": sent_reminders,
        "sent_plan_checks": sent_plan_checks,
        "overdue_tasks": overdue_tasks,
    }
