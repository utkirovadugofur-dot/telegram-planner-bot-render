from __future__ import annotations

import asyncio
import threading
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

from app.db.models import Base, Task, TaskHistory, TaskStatus, User
from app.services.chart_service import Chart, generate_chart
from app.services.report_service import generate_text_report
from app.services.task_service import TaskService


class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine, expire_on_commit=False)
        self.addCleanup(self.db.close)
        self.db.add_all([User(id=1, telegram_id=101), User(id=2, telegram_id=102)])
        self.db.commit()

        self.now = datetime(2026, 1, 3, 0, 20, tzinfo=ZoneInfo("Asia/Tashkent"))
        self.today = self.now.replace(minute=0)
        for module in ("report_service", "chart_service"):
            clock = patch(f"app.services.{module}.now_local", return_value=self.now)
            clock.start()
            self.addCleanup(clock.stop)

    def task(self, user_id=1, **kwargs):
        kwargs.setdefault("created_at", self.now.astimezone(UTC) - timedelta(days=30))
        row = Task(user_id=user_id, title="Задача", **kwargs)
        self.db.add(row)
        self.db.flush()
        return row

    def test_completed_tasks_use_completion_time_and_only_scheduled_denominator(self):
        self.task(status=TaskStatus.completed, completed_at=self.today, deadline_at=self.today)
        self.task(status=TaskStatus.completed, completed_at=self.now, deadline_at=self.today)
        self.task(status=TaskStatus.completed, completed_at=self.now)
        self.task(status=TaskStatus.completed, completed_at=self.today - timedelta(seconds=1))
        self.task(user_id=2, status=TaskStatus.completed, completed_at=self.now)
        text = generate_text_report(self.db, 1, "today")
        self.assertIn("Выполнено · <b>3</b>", text)
        self.assertIn("В срок · 1 из 2 со сроком (50%)", text)
        self.assertIn("Создано · 0", text)
        self.assertIn("Всего задач · 4", text)

    def test_created_and_history_use_server_utc_dates_and_count_events(self):
        utc_midnight = self.today.astimezone(UTC)
        row = self.task(created_at=utc_midnight, postponed_count=9)
        self.task(created_at=utc_midnight - timedelta(seconds=1))
        cancelled = self.task(status=TaskStatus.cancelled)
        other = self.task(user_id=2)
        for task, kind, delta in [
            (row, "postponed", -1),
            (row, "postponed", 0),
            (row, "postponed", 1),
            (other, "postponed", 1),
            (cancelled, "cancelled", 1),
        ]:
            self.db.add(
                TaskHistory(
                    task_id=task.id, event_type=kind, created_at=utc_midnight + timedelta(seconds=delta)
                )
            )
        self.db.commit()
        text = generate_text_report(self.db, 1, "today")
        self.assertIn("Создано · 1", text)
        self.assertIn("Переносов · 2", text)
        self.assertIn("Отменено · 1", text)
        self.assertNotIn("%", text)

    def test_local_week_and_month_across_year_boundary_match_chart(self):
        for offset in (0, 2, 6, 7):
            self.task(status=TaskStatus.completed, completed_at=self.today - timedelta(days=offset))
        self.task(user_id=2, status=TaskStatus.completed, completed_at=self.today)
        week = generate_text_report(self.db, 1, "week")
        self.assertIn("Выполнено · <b>3</b>", week)
        self.assertIn("Завершений в день · 0,4", week)
        self.assertIn("Выполнено · <b>2</b>", generate_text_report(self.db, 1, "month"))
        chart = generate_chart(self.db, 1, "daily")
        self.assertEqual(len(chart.points), 7)
        self.assertEqual(chart.points[0], ("28.12", 1))
        self.assertEqual(chart.points[-1], ("03.01", 1))
        self.assertEqual(sum(count for _, count in chart.points), 3)

    def test_sqlite_server_timestamps_at_exact_midnight(self):
        row = self.task()
        self.db.add(TaskHistory(task_id=row.id, event_type="postponed"))
        self.db.flush()
        # SQLite CURRENT_TIMESTAMP uses seconds; ORM inserts add microseconds.
        self.db.execute(text("UPDATE tasks SET created_at = '2026-01-02 19:00:00'"))
        self.db.execute(text("UPDATE task_history SET created_at = '2026-01-02 19:00:00'"))
        report = generate_text_report(self.db, 1, "today")
        self.assertIn("Создано · 1", report)
        self.assertIn("Переносов · 1", report)

    def test_open_includes_missed_and_due_even_before_cron(self):
        self.task(status=TaskStatus.missed, deadline_at=self.today)
        self.task(deadline_at=self.now)
        self.task()
        self.task(status=TaskStatus.cancelled, deadline_at=self.today)
        self.task(user_id=2, deadline_at=self.today)
        self.assertIn("Открыто · 3, из них просрочено · 2", generate_text_report(self.db, 1, "week"))
        chart = generate_chart(self.db, 1, "status")
        self.assertEqual(dict(chart.points), {"В работе": 1, "Просрочено": 2, "Отменено": 1})
        self.assertIsNone(generate_chart(self.db, 1, "daily"))

    def test_bounded_queries_and_in_memory_png(self):
        self.task(category="work")
        self.task(category="<b>legacy</b>")
        self.task(user_id=2, category="study")
        self.db.commit()
        queries = []
        event.listen(self.engine, "before_cursor_execute", lambda *args: queries.append(args[2]))
        generate_text_report(self.db, 1, "week")
        self.assertEqual(len(queries), 2)
        category = generate_chart(self.db, 1, "category")
        priority = generate_chart(self.db, 1, "priority")
        self.assertEqual(len(queries), 4)
        self.assertEqual(dict(category.points), {"Работа": 1, "Другое": 1})
        self.assertEqual(sum(n for _, n in priority.points), 2)
        self.assertTrue(category.render_png().startswith(b"\x89PNG\r\n\x1a\n"))

    def test_chart_acknowledged_before_render_with_text_fallback(self):
        from app.handlers import reports

        self.task(category="work")
        user = self.db.get(User, 1)
        user.active_menu_chat_id, user.active_menu_message_id = 101, 12
        self.db.commit()
        callback = SimpleNamespace(
            bot=SimpleNamespace(edit_message_text=AsyncMock()),
            message=SimpleNamespace(
                chat=SimpleNamespace(id=101), message_id=12, answer_photo=AsyncMock(side_effect=OSError)
            ),
            data="chart:category",
            from_user=SimpleNamespace(id=101, first_name="Тест", username=None),
            answer=AsyncMock(),
        )
        main_thread = threading.get_ident()

        def render():
            callback.answer.assert_awaited_once()
            self.assertNotEqual(threading.get_ident(), main_thread)
            return b"test image"

        with (
            patch.object(Chart, "render_png", side_effect=render),
            self.assertLogs(reports.logger, level="WARNING"),
        ):
            asyncio.run(reports.send_chart(callback, TaskService(self.db), user))
        self.assertIn("Работа · 1", callback.bot.edit_message_text.await_args.args[0])
        self.assertIsNone(user.temporary_media_message_id)
