import unittest
from unittest.mock import AsyncMock, patch

from fastapi import Request
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from app import main
from app.config import Settings
from app.db import database, migrations
from app.db.models import Base, ReminderLog, Task, TaskHistory, User, UserState


class UpgradeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        self.addCleanup(self.engine.dispose)
        self.enterContext(patch.object(database, "engine", self.engine))
        self.enterContext(patch.object(migrations, "engine", self.engine))
        self.enterContext(patch.object(main, "get_session", lambda: Session(self.engine)))
        self.settings = Settings(
            bot_token="123:test",
            webhook_base_url="https://example.invalid",
            webhook_secret="local-webhook",
            cron_secret="local-cron",
            database_url="sqlite:///:memory:",
        )
        self.enterContext(patch.object(main, "settings", self.settings))

    def test_existing_records_unchanged_after_two_runs(self):
        with self.engine.begin() as db:
            db.exec_driver_sql("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY, telegram_id BIGINT NOT NULL UNIQUE, username VARCHAR(255),
                    first_name VARCHAR(255), timezone VARCHAR(64) NOT NULL, active_menu_chat_id BIGINT,
                    active_menu_message_id INTEGER, active_window_version INTEGER NOT NULL,
                    temporary_media_message_id INTEGER, created_at DATETIME, updated_at DATETIME
                )
            """)
            Base.metadata.create_all(
                db,
                tables=[
                    t for t in Base.metadata.sorted_tables if t.name not in {"users", "reminder_deliveries"}
                ],
            )
            db.exec_driver_sql("DROP INDEX ix_tasks_owner_status_due")
            db.exec_driver_sql("DROP INDEX ix_tasks_owner_completed")
            db.exec_driver_sql("""
                INSERT INTO users (id, telegram_id, timezone, active_menu_message_id, active_window_version)
                VALUES (1, 9200000000, 'Asia/Tashkent', 25, 3)
            """)
        with Session(self.engine) as db:
            db.add(Task(id=21, user_id=1, title="Старый план", postponed_count=2, fail_reason="Причина"))
            db.add(TaskHistory(task_id=21, event_type="postponed", comment="Заметка"))
            db.add(UserState(user_id=1, state="create_title", payload="{}"))
            db.add(ReminderLog(task_id=21, user_id=1, reminder_type="deadline_reminder"))
            db.commit()
        with self.engine.connect() as db:
            originals = {
                table: db.exec_driver_sql(f"SELECT * FROM {table}").all()
                for table in (
                    "users",
                    "tasks",
                    "task_history",
                    "user_states",
                    "reminder_logs",
                    "plan_check_logs",
                )
            }
        for _ in range(2):
            migrations.run_migrations()
        with self.engine.connect() as db:
            for table, rows in originals.items():
                after = db.exec_driver_sql(f"SELECT * FROM {table}").all()
                if table == "users":
                    after = [row[:-1] for row in after]
                self.assertEqual(rows, after)
        with Session(self.engine) as db:
            self.assertFalse(db.scalar(select(User.hourly_prompts)))
        self.assertIn("reminder_deliveries", inspect(self.engine).get_table_names())
        self.assertIn(
            "ix_tasks_owner_status_due",
            {index["name"] for index in inspect(self.engine).get_indexes("tasks")},
        )

    async def test_health_and_cron_require_ready_schema_and_own_header(self):
        self.assertEqual(main.health().status_code, 503)
        migrations.run_migrations()
        self.assertEqual(main.health().status_code, 200)
        request = Request({"type": "http", "path": "/cron/reminders", "headers": []})
        with patch.object(main, "bot", AsyncMock()) as bot:
            for wrong in ("", self.settings.webhook_secret):
                self.assertEqual((await main.scheduled_check(request, wrong)).status_code, 403)
            self.assertEqual(
                (await main.scheduled_check(request, self.settings.cron_secret)).status_code, 200
            )
            self.assertEqual(
                (await main.telegram_webhook(request, self.settings.cron_secret)).status_code, 403
            )
            bot.send_message.assert_not_called()

    async def test_webhook_registration_is_explicit_and_keeps_pending_updates(self):
        with (
            patch.dict("os.environ", {"RENDER": ""}),
            patch.object(main, "create_dispatcher"),
            patch.object(main, "create_bot", return_value=AsyncMock()) as factory,
        ):
            async with main.lifespan(main.app):
                factory.return_value.set_webhook.assert_not_called()
            self.settings.register_webhook = True
            async with main.lifespan(main.app):
                factory.return_value.set_webhook.assert_awaited_once_with(
                    url=self.settings.webhook_url,
                    secret_token=self.settings.webhook_secret,
                    drop_pending_updates=False,
                )

    async def test_render_refuses_ephemeral_sqlite_before_migration(self):
        with patch.dict("os.environ", {"RENDER": "true"}), self.assertRaisesRegex(RuntimeError, "persistent"):
            async with main.lifespan(main.app):
                self.fail("SQLite on Render must not start")
        self.assertEqual(inspect(self.engine).get_table_names(), [])
