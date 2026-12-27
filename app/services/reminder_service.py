from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

from aiogram import Bot
from aiogram.exceptions import AiogramError, TelegramForbiddenError, TelegramRetryAfter
from sqlalchemy import and_, exists, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.db.models import (
    ReminderDelivery,
    ReminderLog,
    Task,
    TaskHistory,
    TaskStatus,
    User,
)
from app.keyboards.task_keyboards import overdue_actions_kb
from app.utils.datetime_utils import now_local
from app.utils.formatting import h, notice_body

logger = logging.getLogger(__name__)
BATCH_SIZE = 50
LEASE = timedelta(seconds=60)
SEND_TIMEOUT = 15
REMINDER = "reminder"
OVERDUE = "overdue"
REMINDER_LOG_TYPE = "deadline_reminder"  # Keep successful V4 sends visible to V3 on rollback.


class Delivery(NamedTuple):
    task_id: int
    user_id: int
    telegram_id: int
    title: str
    deadline_at: datetime | None
    scheduled_at: datetime


def _has_matching_log(session: Session, now: datetime):
    # V3 SQLite stores local wall time for tasks but UTC for server-generated log timestamps.
    scheduled = Task.reminder_at
    if session.get_bind().dialect.name == "sqlite":
        offset = int(now.utcoffset().total_seconds())
        scheduled = func.datetime(scheduled, f"{-offset} seconds")
    rescheduled = exists().where(
        TaskHistory.task_id == ReminderLog.task_id,
        TaskHistory.event_type == "postponed",
        TaskHistory.created_at > ReminderLog.sent_at,
    )
    return exists().where(
        ReminderLog.task_id == Task.id,
        ReminderLog.reminder_type == REMINDER_LOG_TYPE,
        ReminderLog.sent_at >= scheduled,
        ~rescheduled,
    )


def _batch(session: Session, kind: str, telegram_id: int | None) -> list[Delivery]:
    now = now_local()
    scheduled = Task.reminder_at if kind == REMINDER else Task.deadline_at
    unavailable = exists().where(
        ReminderDelivery.task_id == Task.id,
        ReminderDelivery.kind == kind,
        ReminderDelivery.scheduled_at == scheduled,
        or_(ReminderDelivery.sent_at.is_not(None), ReminderDelivery.available_at > now),
    )
    stmt = (
        select(Task.id, Task.user_id, User.telegram_id, Task.title, Task.deadline_at, scheduled)
        .join(Task.user)
        .where(Task.status == TaskStatus.active, scheduled <= now, ~unavailable)
        .order_by(scheduled, Task.id)
        .limit(BATCH_SIZE)
    )
    if telegram_id is not None:
        stmt = stmt.where(User.telegram_id == telegram_id)
    if kind == REMINDER:
        stmt = stmt.where(
            or_(Task.deadline_at.is_(None), Task.deadline_at > now), ~_has_matching_log(session, now)
        )
    rows = [Delivery(*row) for row in session.execute(stmt)]
    session.commit()
    return rows


def _claim(session: Session, item: Delivery, kind: str) -> int | None:
    # Recheck the schedule in the write itself. Other sends in this batch may have taken time.
    now = now_local()
    insert = sqlite_insert if session.get_bind().dialect.name == "sqlite" else postgres_insert
    scheduled = Task.reminder_at if kind == REMINDER else Task.deadline_at
    source = select(Task.id, literal(kind), scheduled, literal(1), literal(now + LEASE)).where(
        Task.id == item.task_id,
        Task.user_id == item.user_id,
        Task.status == TaskStatus.active,
        Task.title == item.title,
        scheduled == item.scheduled_at,
    )
    if kind == REMINDER:
        source = source.where(
            Task.deadline_at == item.deadline_at,
            or_(Task.deadline_at.is_(None), Task.deadline_at > now),
        )
    claim = insert(ReminderDelivery).from_select(
        ["task_id", "kind", "scheduled_at", "attempts", "available_at"], source
    )
    claim = claim.on_conflict_do_update(
        index_elements=["task_id", "kind", "scheduled_at"],
        set_={"attempts": ReminderDelivery.attempts + 1, "available_at": now + LEASE, "last_error": None},
        where=and_(ReminderDelivery.sent_at.is_(None), ReminderDelivery.available_at <= now),
    ).returning(ReminderDelivery.attempts)
    attempt = session.scalar(claim)
    session.commit()
    return attempt


def _finish(session: Session, item: Delivery, kind: str, attempt: int, error: Exception | None) -> None:
    # An expired worker cannot overwrite a newer attempt's result.
    current = update(ReminderDelivery).where(
        ReminderDelivery.task_id == item.task_id,
        ReminderDelivery.kind == kind,
        ReminderDelivery.scheduled_at == item.scheduled_at,
        ReminderDelivery.attempts == attempt,
        ReminderDelivery.sent_at.is_(None),
    )
    now = now_local()
    if error is not None:
        if isinstance(error, TelegramRetryAfter):
            delay = max(error.retry_after, 1)
        elif isinstance(error, TelegramForbiddenError):
            delay = 6 * 3600
        else:
            delay = min(30 * 2 ** min(attempt - 1, 5), 900)
        error_name = type(error).__name__
        logger.warning("Delivery %s failed (%s), retry in %ss", kind, error_name, delay)
        session.execute(current.values(available_at=now + timedelta(seconds=delay), last_error=error_name))
    else:
        sent_at = now.astimezone(UTC)
        changed = session.execute(current.values(sent_at=sent_at)).rowcount
        if changed:
            log_type = REMINDER_LOG_TYPE if kind == REMINDER else OVERDUE
            session.add(
                ReminderLog(
                    task_id=item.task_id, user_id=item.user_id, reminder_type=log_type, sent_at=sent_at
                )
            )
            if kind == OVERDUE:
                _mark_missed(session, item)
    session.commit()


def _mark_missed(session: Session, item: Delivery) -> None:
    stmt = (
        update(Task)
        .where(
            Task.id == item.task_id, Task.status == TaskStatus.active, Task.deadline_at == item.scheduled_at
        )
        .values(status=TaskStatus.missed)
        .execution_options(synchronize_session="fetch")
    )
    if session.execute(stmt).rowcount:
        session.add(
            TaskHistory(task_id=item.task_id, event_type="missed", old_value="active", new_value="missed")
        )


async def _deliver(session: Session, bot: Bot, kind: str, telegram_id: int | None) -> tuple[int, int]:
    batch = _batch(session, kind, telegram_id)
    sent = 0
    for item in batch:
        attempt = _claim(session, item, kind)
        if attempt is None:
            continue
        heading = "🔔 Напоминание" if kind == REMINDER else "⏰ Срок наступил"
        text = f"<b>{heading}</b>\n\n{h(notice_body(item.title, item.deadline_at))}"
        try:
            await asyncio.wait_for(
                bot.send_message(item.telegram_id, text, reply_markup=overdue_actions_kb(item.task_id)),
                timeout=SEND_TIMEOUT,
            )
        except (AiogramError, OSError) as exc:
            _finish(session, item, kind, attempt, exc)
        else:
            _finish(session, item, kind, attempt, None)
            sent += 1
    return len(batch), sent


async def check_due_reminders(
    session: Session, bot: Bot, user_telegram_id: int | None = None
) -> tuple[int, int]:
    return await _deliver(session, bot, REMINDER, user_telegram_id)


async def check_overdue_tasks(
    session: Session, bot: Bot, user_telegram_id: int | None = None
) -> tuple[int, int]:
    return await _deliver(session, bot, OVERDUE, user_telegram_id)
