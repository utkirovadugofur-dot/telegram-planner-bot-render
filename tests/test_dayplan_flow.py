"""Drive the real aiogram router with a local DB and a recording Telegram transport."""

import unittest
from datetime import timedelta
from unittest.mock import patch

from aiogram import Bot
from aiogram.methods import AnswerCallbackQuery, EditMessageText, SendMessage
from aiogram.types import Message, Update
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.bot import create_dispatcher
from app.db.models import Base, Task, TaskHistory, TaskStatus, User, UserState
from app.utils.datetime_utils import now_local
from app.utils.formatting import notice_body, parse_minutes


class LocalBot(Bot):
    async def __call__(self, method, request_timeout=None):
        self.calls.append(method)
        if isinstance(method, SendMessage):
            self.menu_id += 1
            return Message.model_validate(
                {
                    "chat": {"id": method.chat_id, "type": "private"},
                    "message_id": self.menu_id,
                    "date": 1800000000,
                    "text": method.text,
                },
                context={"bot": self},
            )
        return True


class FlowTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.dispatcher = create_dispatcher()

    def setUp(self):
        engine = create_engine("sqlite:///:memory:")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.sessions = sessionmaker(engine, expire_on_commit=False, autoflush=False)
        self.enterContext(patch("app.services.task_service.get_session", self.sessions))
        self.bot = LocalBot("123:test")
        self.bot.menu_id = 100
        self.bot.calls = []
        self.addAsyncCleanup(self.bot.session.close)
        self.sequence = 0

    async def send(self, text=None, action=None, source=None, chat_id=11):
        self.sequence += 1
        sender = {"id": 11, "first_name": "Тест", "is_bot": False}
        message = {
            "message_id": source or self.bot.menu_id,
            "date": 1800000000,
            "chat": {"id": chat_id, "type": "private" if chat_id == 11 else "group"},
            "from": sender,
            "text": text or "Меню",
        }
        if action:
            payload = {
                "callback_query": {
                    "id": str(self.sequence),
                    "from": sender,
                    "chat_instance": "abc",
                    "message": message,
                    "data": action,
                }
            }
        else:
            payload = {"message": message}
        self.bot.calls.clear()
        update = Update.model_validate({"update_id": self.sequence, **payload}, context={"bot": self.bot})
        await self.dispatcher.feed_update(self.bot, update)
        if action:
            self.assertEqual(sum(isinstance(c, AnswerCallbackQuery) for c in self.bot.calls), 1)
        for call in self.bot.calls:
            if isinstance(call, (SendMessage, EditMessageText)) and call.reply_markup:
                for row in call.reply_markup.inline_keyboard:
                    for button in row:
                        self.assertLessEqual(len(button.callback_data.encode()), 64)

    def screen(self):
        return next(c for c in reversed(self.bot.calls) if isinstance(c, (SendMessage, EditMessageText)))

    def buttons(self):
        return [b.callback_data for row in self.screen().reply_markup.inline_keyboard for b in row]

    async def test_quick_capture_edit_finish_and_empty_list(self):
        await self.send("/list")
        self.assertIn("пусто", self.screen().text)
        await self.send("Проверить <отчёт> & бюджет")
        self.assertIn("Сохранить без срока", self.screen().reply_markup.inline_keyboard[0][0].text)
        self.assertIn("&lt;отчёт&gt; &amp;", self.screen().text)
        await self.send(action="create:deadline:none")
        self.assertIn("task:edit:1", self.buttons())
        await self.send(action="create:deadline:none")
        await self.send("/list")
        self.assertIn("open:1:all:0", self.buttons())
        await self.send(action="open:1:all:0")
        await self.send(action="task:edit:1")
        await self.send("Подписать отчёт")
        await self.send(action="task:finish:1")
        await self.send(action="task:finish:1")
        await self.send("/report")
        self.assertIn("Выполнено · <b>1</b>", self.screen().text)
        await self.send(action="list:history:0")
        self.assertIn("open:1:history:0", self.buttons())
        with self.sessions() as db:
            task = db.scalars(select(Task)).one()
            self.assertEqual(task.title, "Подписать отчёт")
            self.assertEqual(task.status, TaskStatus.completed)
            self.assertEqual(
                list(db.scalars(select(TaskHistory.event_type).order_by(TaskHistory.id))),
                ["created", "renamed", "completed"],
            )

    async def test_schedule_and_move_with_optional_details(self):
        await self.send("/add Подготовить материалы")
        for action in (
            "create:details",
            "create:category:work",
            "create:priority:high",
            "create:duration:manual",
        ):
            self.assertIn(action, self.buttons())
            await self.send(action=action)
        await self.send("1 час 30 мин")
        await self.send(action="create:deadline:tomorrow")
        await self.send("14:35")
        await self.send(action="create:reminder:30")
        with self.sessions() as db:
            task = db.get(Task, 1)
            self.assertEqual(task.deadline_at.strftime("%H:%M"), "14:35")
            self.assertEqual(task.reminder_at.strftime("%H:%M"), "14:05")
            self.assertEqual(task.estimated_minutes, 90)
            self.assertEqual(task.category, "work")
        await self.send(action="task:postpone:1")
        await self.send(action="postpone:deadline:week")
        pick = next(action for action in self.buttons() if action.endswith(":13:00"))
        await self.send(action=pick)
        await self.send(action="postpone:reminder:60")
        with self.sessions() as db:
            task = db.get(Task, 1)
            self.assertEqual(task.reminder_at.strftime("%H:%M"), "12:00")
            self.assertEqual(task.postponed_count, 1)

    async def test_paging_ownership_and_overdue_notifications_preserve_draft(self):
        with self.sessions.begin() as db:
            db.add_all([User(id=1, telegram_id=11), User(id=2, telegram_id=22)])
            db.add_all([Task(id=i, user_id=1, title=f"Задача {i}") for i in range(1, 13)])
            db.add(Task(id=13, user_id=2, title="Чужая задача"))
            db.add(
                Task(
                    id=14,
                    user_id=1,
                    title="Срок вышел",
                    status=TaskStatus.missed,
                    deadline_at=now_local() - timedelta(days=1),
                )
            )
        await self.send("/list")
        self.assertIn("open:14:all:0", self.buttons())
        seen = []
        for i in range(3):
            if i:
                await self.send(action=f"list:all:{i}")
            seen.extend(int(a.split(":")[1]) for a in self.buttons() if a.startswith("open:"))
        self.assertCountEqual(seen, [*range(1, 13), 14])
        await self.send(action="task:finish:13")
        await self.send(action="notice:finish:13", source=900)
        await self.send(action="task:finish:1", source=899)
        await self.send("/add Новый план")
        await self.send("Старое уведомление", action="notice:finish:14", source=901)
        with self.sessions() as db:
            task = db.get(Task, 14)
            self.assertEqual(task.status, TaskStatus.missed)
            body = notice_body(task.title, task.deadline_at)
        await self.send(f"Срок наступил\n\n{body}", action="notice:finish:14", source=902)
        with self.sessions() as db:
            self.assertEqual(db.get(Task, 13).status, TaskStatus.active)
            self.assertEqual(db.get(Task, 1).status, TaskStatus.active)
            self.assertEqual(db.get(Task, 14).status, TaskStatus.completed)
            self.assertEqual(db.get(UserState, 1).state, "create_deadline")
        await self.send(action="create:deadline:none")
        self.assertIn("Новый план", self.screen().text)

    async def test_clear_requires_current_confirmation_and_keeps_history(self):
        await self.send("/add Несрочно")
        await self.send(action="create:deadline:none")
        await self.send("/clear")
        self.assertIn("archive:1", self.buttons())
        await self.send(action="menu:active")
        await self.send(action="archive:1")
        with self.sessions() as db:
            self.assertEqual(db.get(Task, 1).status, TaskStatus.active)
        await self.send("/clear")
        await self.send(action="archive:1")
        await self.send("/done 1")
        with self.sessions() as db:
            self.assertEqual(db.get(Task, 1).status, TaskStatus.cancelled)
            self.assertEqual(db.query(TaskHistory).count(), 2)

    async def test_groups_ignored_and_invalid_input_does_not_create_tasks(self):
        await self.send("/list", chat_id=-100)
        self.assertFalse(self.bot.calls)
        await self.send("/start")
        await self.send(action="menu:create", source=99)
        with self.sessions() as db:
            self.assertIsNone(db.get(UserState, 1))
        await self.send("а" * 501)
        self.assertIn("500", self.screen().text)
        await self.send("Проверка")
        await self.send(action="create:day:2000-01-01")
        await self.send(action="create:reminder:none")
        await self.send(action="menu:home")
        with self.sessions() as db:
            self.assertEqual(db.query(Task).count(), 0)
            self.assertIsNone(db.get(UserState, 1))

    def test_minutes(self):
        for text in ("1 ч 30 мин", "1,5 часа", "1ч 30м", "90"):
            self.assertEqual(parse_minutes(text), 90)
        for text in ("0", "¹", "9000000000", "1" * 500, "потом 10", "-1"):
            self.assertIsNone(parse_minutes(text))

    async def test_calendar_back_and_filter_survive_rename_and_cancel_decline(self):
        await self.send("Заявка")
        await self.send(action="create:deadline:calendar")
        self.assertIn("create:back", self.buttons())
        await self.send(action="create:back")
        await self.send(action="create:deadline:none")
        await self.send(action="list:inbox:0")
        await self.send(action="open:1:inbox:0")
        self.assertIn("task:edit:1:inbox:0", self.buttons())
        await self.send(action="task:edit:1:inbox:0")
        await self.send("Проверить заявку")
        self.assertIn("list:inbox:0", self.buttons())
        await self.send(action="task:cancel:1:inbox:0")
        self.assertIn("open:1:inbox:0", self.buttons())
        await self.send(action="open:1:inbox:0")
        self.assertIn("list:inbox:0", self.buttons())
        self.assertIn("Проверить заявку", self.screen().text)

    async def test_first_deadline_and_reminder_edit_are_not_postponements(self):
        await self.send("Позвонить")
        await self.send(action="create:deadline:none")
        for option in ("none", "30"):
            await self.send(action="task:postpone:1")
            await self.send(action="postpone:deadline:tomorrow")
            await self.send("16:40")
            await self.send(action=f"postpone:reminder:{option}")
        with self.sessions() as db:
            task = db.get(Task, 1)
            self.assertEqual(task.postponed_count, 0)
            self.assertEqual(task.reminder_at.strftime("%H:%M"), "16:10")
            self.assertEqual(
                list(db.scalars(select(TaskHistory.event_type).order_by(TaskHistory.id))),
                ["created", "scheduled", "reminder_changed"],
            )
