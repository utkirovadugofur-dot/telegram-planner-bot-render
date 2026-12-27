from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.db.models import PlanCheckLog, User, UserState
from app.services.reminder_service import check_due_reminders, check_overdue_tasks
from app.utils.datetime_utils import now_local

logger = logging.getLogger(__name__)


async def run_reminders(session: Session, bot: Bot) -> dict[str, int]:
    checked_reminders, sent = await check_due_reminders(session, bot)
    checked_deadlines, overdue = await check_overdue_tasks(session, bot)
    return {
        "checked_tasks": checked_reminders + checked_deadlines,
        "sent_reminders": sent,
        "sent_plan_checks": 0,
        "overdue_tasks": overdue,
    }


async def run_hourly_check(session: Session, bot: Bot) -> dict[str, int]:
    result = await run_reminders(session, bot)
    now = now_local()
    if not 8 <= now.hour <= 22:
        return result

    hour_key = now.strftime("%Y-%m-%d %H")
    users = session.execute(
        select(User.id, User.telegram_id)
        .where(
            User.hourly_prompts.is_(True),
            ~exists().where(PlanCheckLog.user_id == User.id, PlanCheckLog.check_type == hour_key),
            ~exists().where(UserState.user_id == User.id, UserState.state != "idle"),
        )
        .order_by(User.id)
        .limit(100)
    ).all()
    session.commit()
    for user_id, telegram_id in users:
        try:
            await bot.send_message(telegram_id, "Есть новые планы? Напиши задачу или используй /add.")
        except (TelegramAPIError, OSError) as exc:
            logger.warning("Hourly prompt unavailable (%s)", type(exc).__name__)
            continue
        session.add(PlanCheckLog(user_id=user_id, check_type=hour_key))
        session.commit()
        result["sent_plan_checks"] += 1
    return result
