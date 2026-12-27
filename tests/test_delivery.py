from __future__ import annotations

import asyncio
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.methods import SendMessage
from sqlalchemy import create_engine, event, select, update
from sqlalchemy.orm import sessionmaker

from app.db.models import (
    Base,
    ReminderDelivery,
    ReminderLog,
    Task,
    TaskHistory,
    TaskStatus,
    User,
)
from app.services import reminder_service as reminders
from app.utils.datetime_utils import tz


class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        engine = create_engine("sqlite:///:memory:")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.session_factory = sessionmaker(engine, autoflush=False, expire_on_commit=False)
        self.session = self.enterContext(self.session_factory())
        self.session.add_all([User(id=1, telegram_id=101), User(id=2, telegram_id=202)])
        self.session.commit()
        self.now = datetime(2026, 7, 5, 11, 0, tzinfo=tz())
        self.enterContext(patch.object(reminders, "now_local", side_effect=lambda: self.now))
        self.bot = AsyncMock()

    def add_task(self, owner=1, *, overdue=False):
        task = Task(
            user_id=owner,
            title="План <1>",
            deadline_at=self.now if overdue else self.now + timedelta(hours=1),
            reminder_at=self.now - timedelta(minutes=1),
        )
        self.session.add(task)
        self.session.commit()
        return task

    async def test_concurrent_checks_do_not_hold_a_transaction_or_send_twice(self):
        self.add_task()
        other = self.enterContext(self.session_factory())
        competing_batch = reminders._batch(other, reminders.REMINDER, None)

        async def send(chat_id, text, reply_markup):
            self.assertFalse(self.session.in_transaction())
            self.assertEqual(chat_id, 101)
            self.assertIn("План &lt;1&gt;", text)
            self.assertTrue(reply_markup.inline_keyboard)
            self.assertIsNone(reminders._claim(other, competing_batch[0], reminders.REMINDER))

        self.bot.send_message.side_effect = send
        results = await asyncio.gather(
            reminders.check_due_reminders(self.session, self.bot),
            reminders.check_due_reminders(other, self.bot),
        )
        self.assertCountEqual(results, [(1, 1), (0, 0)])
        self.assertEqual(self.bot.send_message.await_count, 1)
        self.assertEqual(self.session.query(ReminderLog).count(), 1)

    async def test_cancelled_request_is_recovered_after_lease(self):
        self.add_task()
        self.bot.send_message.side_effect = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await reminders.check_due_reminders(self.session, self.bot)
        self.assertEqual(await reminders.check_due_reminders(self.session, self.bot), (0, 0))
        self.now += reminders.LEASE
        self.bot.send_message.side_effect = None
        self.assertEqual(await reminders.check_due_reminders(self.session, self.bot), (1, 1))
        self.assertEqual(self.session.query(ReminderDelivery).one().attempts, 2)

    async def test_retry_after_is_observed_for_overdue_and_only_success_marks_missed(self):
        task = self.add_task(overdue=True)
        self.bot.send_message.side_effect = TelegramRetryAfter(
            method=SendMessage(chat_id=101, text="test"), message="slow down", retry_after=87
        )
        self.assertEqual(await reminders.check_due_reminders(self.session, self.bot), (0, 0))
        self.assertEqual(await reminders.check_overdue_tasks(self.session, self.bot), (1, 0))
        self.assertEqual(task.status, TaskStatus.active)
        self.assertEqual(self.session.query(ReminderLog).count(), 0)
        self.bot.send_message.side_effect = None
        self.now += timedelta(seconds=86)
        self.assertEqual(await reminders.check_overdue_tasks(self.session, self.bot), (0, 0))
        self.now += timedelta(seconds=1)
        self.assertEqual(await reminders.check_overdue_tasks(self.session, self.bot), (1, 1))
        self.assertEqual(task.status, TaskStatus.missed)
        self.assertEqual(self.session.query(TaskHistory).one().event_type, "missed")
        self.assertEqual(self.session.query(ReminderLog).one().reminder_type, "overdue")
        self.assertEqual(await reminders.check_overdue_tasks(self.session, self.bot), (0, 0))

    async def test_no_starvation_when_first_page_is_sent_or_waiting(self):
        self.enterContext(patch.object(reminders, "BATCH_SIZE", 2))
        self.add_task()
        self.add_task(2)
        self.add_task(2)
        self.bot.send_message.side_effect = [
            TelegramForbiddenError(method=SendMessage(chat_id=101, text="test"), message="blocked"),
            None,
            None,
        ]
        self.assertEqual(await reminders.check_due_reminders(self.session, self.bot), (2, 1))
        self.assertEqual(await reminders.check_due_reminders(self.session, self.bot), (1, 1))
        self.assertEqual([call.args[0] for call in self.bot.send_message.await_args_list], [101, 202, 202])
        statements = []
        event.listen(
            self.session.get_bind(), "before_cursor_execute", lambda *args: statements.append(args[2])
        )
        self.assertEqual(await reminders.check_due_reminders(self.session, self.bot), (0, 0))
        self.assertEqual(len(statements), 1)

    async def test_network_error_is_retried_unless_superseded_by_deadline(self):
        self.add_task()
        self.add_task(2)
        self.bot.send_message.side_effect = [TimeoutError(), OSError(), None, None]
        self.assertEqual(await reminders.check_due_reminders(self.session, self.bot), (2, 0))
        self.assertEqual(await reminders.check_due_reminders(self.session, self.bot), (0, 0))
        self.now += timedelta(minutes=1)
        self.assertEqual(await reminders.check_due_reminders(self.session, self.bot, 101), (1, 1))
        self.now += timedelta(hours=1)
        self.assertEqual(await reminders.check_due_reminders(self.session, self.bot, 202), (0, 0))
        self.assertEqual(await reminders.check_overdue_tasks(self.session, self.bot, 202), (1, 1))

    async def test_legacy_utc_log_then_two_new_schedules_for_the_same_task(self):
        task = self.add_task()
        self.session.add(
            ReminderLog(
                user_id=1,
                task_id=task.id,
                reminder_type="deadline_reminder",
                sent_at=self.now.astimezone(UTC),
            )
        )
        self.session.commit()
        self.assertEqual(await reminders.check_due_reminders(self.session, self.bot), (0, 0))
        for _ in range(2):
            self.now += timedelta(minutes=5)
            task.reminder_at = self.now
            task.deadline_at = self.now + timedelta(hours=1)
            self.session.commit()
            self.assertEqual(await reminders.check_due_reminders(self.session, self.bot), (1, 1))
            self.assertEqual(await reminders.check_due_reminders(self.session, self.bot), (0, 0))
        self.assertEqual(self.session.query(ReminderDelivery).count(), 2)
        logs = list(self.session.scalars(select(ReminderLog.reminder_type)))
        self.assertEqual(logs, ["deadline_reminder"] * 3)

    async def test_late_legacy_log_does_not_hide_a_later_reschedule(self):
        task = self.add_task()
        now_utc = self.now.astimezone(UTC)
        self.session.add_all(
            [
                ReminderLog(
                    user_id=1,
                    task_id=task.id,
                    reminder_type="deadline_reminder",
                    sent_at=now_utc - timedelta(seconds=45),
                ),
                TaskHistory(
                    task_id=task.id, event_type="postponed", created_at=now_utc - timedelta(seconds=30)
                ),
            ]
        )
        self.session.commit()
        self.assertEqual(await reminders.check_due_reminders(self.session, self.bot), (1, 1))

    async def test_completion_and_postponement_during_send_are_preserved(self):
        done = self.add_task(overdue=True)
        moved = self.add_task(2, overdue=True)

        async def send(chat_id, text, reply_markup):
            with self.session_factory.begin() as writer:
                if chat_id == 101:
                    writer.execute(update(Task).where(Task.id == done.id).values(status=TaskStatus.completed))
                else:
                    writer.execute(
                        update(Task)
                        .where(Task.id == moved.id)
                        .values(
                            deadline_at=self.now + timedelta(days=1),
                            reminder_at=self.now + timedelta(hours=23),
                        )
                    )

        self.bot.send_message.side_effect = send
        self.assertEqual(await reminders.check_overdue_tasks(self.session, self.bot), (2, 2))
        statuses = list(self.session.scalars(select(Task.status).order_by(Task.id)))
        self.assertEqual(statuses, [TaskStatus.completed, TaskStatus.active])
        self.assertEqual(self.session.query(TaskHistory).count(), 0)
