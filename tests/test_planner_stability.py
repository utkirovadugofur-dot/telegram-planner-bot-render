from __future__ import annotations

import asyncio
import unittest
from datetime import timedelta
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base, ReminderLog, Task, TaskPriority, TaskStatus, User
from app.services.chart_service import generate_chart
from app.services.reminder_service import check_due_reminders
from app.services.report_service import generate_text_report
from app.services.scheduler_service import run_hourly_check
from app.services.task_service import TaskService
from app.utils.datetime_utils import now_local
from app.utils.telegram import render_window, render_window_to_user


class FakeBot:
    def __init__(self, fail_edit: bool = False) -> None:
        self.fail_edit = fail_edit
        self.sent_messages: list[tuple[int, str, object]] = []
        self.edits: list[tuple[int, int, str]] = []
        self.disabled: list[tuple[int, int]] = []
        self.deleted: list[tuple[int, int]] = []
        self.next_message_id = 100

    async def send_message(self, chat_id, text, reply_markup=None):
        self.next_message_id += 1
        self.sent_messages.append((chat_id, text, reply_markup))
        return SimpleNamespace(chat=SimpleNamespace(id=chat_id), message_id=self.next_message_id)

    async def edit_message_text(self, text, chat_id, message_id, reply_markup=None):
        if self.fail_edit:
            from aiogram.exceptions import TelegramBadRequest

            raise TelegramBadRequest(method=None, message="message can't be edited")
        self.edits.append((chat_id, message_id, text))
        return True

    async def edit_message_reply_markup(self, chat_id, message_id, reply_markup=None):
        self.disabled.append((chat_id, message_id))
        return True

    async def delete_message(self, chat_id, message_id):
        self.deleted.append((chat_id, message_id))
        return True


class FakeMessage:
    def __init__(self, bot: FakeBot, chat_id: int, message_id: int) -> None:
        self.bot = bot
        self.chat = SimpleNamespace(id=chat_id)
        self.message_id = message_id

    async def edit_text(self, text, reply_markup=None):
        self.bot.edits.append((self.chat.id, self.message_id, text))
        return self

    async def answer(self, text, reply_markup=None):
        return await self.bot.send_message(self.chat.id, text, reply_markup=reply_markup)


class FakeCallback:
    def __init__(self, bot: FakeBot, message_id: int, user_id: int = 123, chat_id: int = 123) -> None:
        self.bot = bot
        self.message = FakeMessage(bot, chat_id, message_id)
        self.from_user = SimpleNamespace(id=user_id)
        self.answers: list[tuple[str | None, bool]] = []

    async def answer(self, text=None, show_alert=False):
        self.answers.append((text, show_alert))


class PlannerStabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def tearDown(self) -> None:
        self.engine.dispose()

    def user(self, session) -> User:
        user = User(telegram_id=123, username="u", first_name="U")
        session.add(user)
        session.commit()
        session.refresh(user)
        return user

    def test_render_window_uses_active_message(self):
        session = self.Session()
        service = TaskService(session)
        user = self.user(session)
        service.remember_active_menu(user, 123, 10)
        bot = FakeBot()
        asyncio.run(render_window_to_user(bot, service, user, "Hello"))
        self.assertEqual(bot.edits, [(123, 10, "Hello")])
        self.assertEqual(bot.sent_messages, [])

    def test_render_window_deactivates_old_when_edit_fails(self):
        session = self.Session()
        service = TaskService(session)
        user = self.user(session)
        service.remember_active_menu(user, 123, 10)
        bot = FakeBot(fail_edit=True)
        asyncio.run(render_window_to_user(bot, service, user, "Hello"))
        self.assertIn((123, 10), bot.disabled)
        self.assertEqual(len(bot.sent_messages), 1)

    def test_hourly_check_window_and_duplicate_protection(self):
        session = self.Session()
        user = self.user(session)
        bot = FakeBot()
        self.assertEqual(asyncio.run(run_hourly_check(session, bot))["sent_plan_checks"], 0)
        user.hourly_prompts = True
        session.commit()
        first = asyncio.run(run_hourly_check(session, bot))
        second = asyncio.run(run_hourly_check(session, bot))
        if 8 <= now_local().hour <= 22:
            self.assertEqual(first["sent_plan_checks"], 1)
            self.assertEqual(second["sent_plan_checks"], 0)
        else:
            self.assertEqual(first["sent_plan_checks"], 0)
            self.assertEqual(second["sent_plan_checks"], 0)

    def test_reminder_duplicate_protection(self):
        session = self.Session()
        user = self.user(session)
        task = Task(
            user_id=user.id,
            title="Reminder",
            priority=TaskPriority.low,
            status=TaskStatus.active,
            reminder_at=now_local() - timedelta(minutes=1),
            deadline_at=now_local() + timedelta(hours=1),
        )
        session.add(task)
        session.commit()
        bot = FakeBot()
        first = asyncio.run(check_due_reminders(session, bot))
        second = asyncio.run(check_due_reminders(session, bot))
        self.assertEqual(first[1], 1)
        self.assertEqual(second[1], 0)
        self.assertEqual(session.query(ReminderLog).count(), 1)

    def test_report_without_data(self):
        session = self.Session()
        user = self.user(session)
        text = generate_text_report(session, user.id, "today")
        self.assertIn("Всего задач", text)
        self.assertIn("<b>0</b>", text)

    def test_chart_without_data(self):
        session = self.Session()
        user = self.user(session)
        self.assertIsNone(generate_chart(session, user.id, "status"))

    def test_repeated_complete_is_idempotent(self):
        session = self.Session()
        service = TaskService(session)
        user = self.user(session)
        task = service.create_task(user, {"title": "Done", "priority": "low"})
        service.complete_task(task, "ok")
        again = service.complete_task(task, "again")
        self.assertEqual(again.status, TaskStatus.completed)
        self.assertEqual(again.completion_comment, "ok")

    def test_return_home_keeps_active_menu_record(self):
        session = self.Session()
        service = TaskService(session)
        user = self.user(session)
        bot = FakeBot()
        asyncio.run(render_window_to_user(bot, service, user, "Menu"))
        self.assertIsNotNone(user.active_menu_message_id)

    def test_callback_steps_edit_same_window_without_new_messages(self):
        session = self.Session()
        service = TaskService(session)
        user = self.user(session)
        service.remember_active_menu(user, 123, 10)
        bot = FakeBot()
        callback = FakeCallback(bot, message_id=10)
        asyncio.run(render_window(callback, service, user, "Step 1"))
        asyncio.run(render_window(callback, service, user, "Step 2"))
        self.assertEqual(bot.sent_messages, [])
        self.assertEqual([edit[2] for edit in bot.edits], ["Step 1", "Step 2"])

    def test_old_callback_ignored_and_buttons_disabled(self):
        session = self.Session()
        service = TaskService(session)
        user = self.user(session)
        service.remember_active_menu(user, 123, 10)
        bot = FakeBot()
        callback = FakeCallback(bot, message_id=9)
        result = asyncio.run(render_window(callback, service, user, "Should not run"))
        self.assertTrue(result.stale)
        self.assertIn((123, 9), bot.disabled)
        self.assertEqual(callback.answers[0][0], "Это старое меню. Используй последнее окно управления.")


if __name__ == "__main__":
    unittest.main()
