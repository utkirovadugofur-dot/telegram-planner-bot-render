import json
import os
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path
from sqlite3 import connect
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

from sqlalchemy import URL, create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.services.report_service import generate_text_report
from scripts.import_main import import_main


def old_task(user_id):
    created = "2025-05-01T23:00:00+02:00"
    return {
        "user_id": user_id,
        "id": 1,
        "text": "Дело",
        "status": "active",
        "created_at": created,
        "deadline_date": None,
        "deadline_time": None,
        "completed_at": None,
        "completion_comment": None,
        "fail_reason": None,
        "postponed_count": 0,
        "history": [{"event": "created", "at": created}],
    }


class ImportMainTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.output = self.folder / "rehearsal.sqlite"
        self.tasks = self.folder / "tasks.json"
        self.states = self.folder / "user_states.json"
        self.states.write_text("{}", encoding="utf-8")

    def run_import(self, data):
        self.tasks.write_text(json.dumps(data), encoding="utf-8")
        return import_main(self.folder, self.output, "Europe/Berlin", "Asia/Tashkent")

    def test_preserves_owners_history_and_drafts(self):
        task = old_task(11)
        end = "2025-05-03T15:00:00+02:00"
        task.update(
            text="Д" * 501,
            status="completed",
            completed_at=end,
            completion_comment="Готово",
            deadline_date="2025-05-03",
            postponed_count=1,
            fail_reason="Звонок",
        )
        task["history"].extend(
            [
                {
                    "event": "postponed",
                    "at": "2025-05-02T08:00:00+02:00",
                    "reason": "Звонок",
                    "deadline_date": "2025-05-03",
                    "deadline_time": None,
                },
                {"event": "completed", "at": end, "comment": "Готово"},
            ]
        )
        draft = {"state": "add_waiting_deadline", "task_text": "Дополнить"}
        self.states.write_text(json.dumps({"33": draft}), encoding="utf-8")
        totals = self.run_import({"11": [task], "22": [old_task(22)]})
        self.assertEqual(totals, {"users": 3, "tasks": 2, "events": 4, "drafts": 1})
        with closing(connect(self.output)) as db:
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            mappings = db.execute("""SELECT u.telegram_id, l.legacy_task_id, l.source_json FROM legacy_tasks l
                JOIN tasks t ON t.id=l.task_id JOIN users u ON u.id=t.user_id ORDER BY u.telegram_id""").fetchall()
            self.assertEqual([(u, i) for u, i, _ in mappings], [(11, 1), (22, 1)])
            self.assertEqual(json.loads(mappings[0][2]), task)
            result = db.execute("""SELECT length(title), description, status, completion_comment, fail_reason,
                datetime(created_at), datetime(updated_at), datetime(deadline_at), datetime(completed_at)
                FROM tasks WHERE status='completed'""").fetchone()
            self.assertEqual(
                result,
                (
                    500,
                    task["text"],
                    "completed",
                    "Готово",
                    "Звонок",
                    "2025-05-01 21:00:00",
                    "2025-05-03 13:00:00",
                    "2025-05-04 02:59:00",
                    "2025-05-03 18:00:00",
                ),
            )
            self.assertEqual(
                db.execute("SELECT event_type, comment FROM task_history ORDER BY id").fetchall(),
                [("created", None), ("postponed", "Звонок"), ("completed", "Готово"), ("created", None)],
            )
            self.assertEqual(db.execute("SELECT * FROM user_states").fetchall(), [])
            raw = db.execute("SELECT source_json FROM legacy_drafts WHERE telegram_id=33").fetchone()[0]
            self.assertEqual(json.loads(raw), draft)

    def test_report_at_local_midnight_counts_only_new_day_events(self):
        task = old_task(11)
        task["created_at"] = task["history"][0]["at"] = "2025-05-01T20:59:59+02:00"
        task["postponed_count"] = 1
        task["history"].append(
            {
                "event": "postponed",
                "at": "2025-05-01T21:00:01+02:00",
                "reason": "Звонок",
                "deadline_date": None,
                "deadline_time": None,
            }
        )
        self.run_import({"11": [task]})
        engine = create_engine(URL.create("sqlite", database=str(self.output)))
        self.addCleanup(engine.dispose)
        now = datetime(2025, 5, 2, 0, 0, 5, tzinfo=ZoneInfo("Asia/Tashkent"))
        with Session(engine) as session, patch("app.services.report_service.now_local", return_value=now):
            report = generate_text_report(session, 1, "today")
        self.assertIn("Создано · 0", report)
        self.assertIn("Переносов · 1", report)

    def test_rejects_corrupt_source_without_partial_database(self):
        for data in [
            [],
            {"11": [old_task(11), old_task(11)]},
            {"11": [old_task(22)]},
            {"11": [old_task(11)], "22": [dict(old_task(22), status="bad")]},
            {"11": [dict(old_task(11), deadline_date="2025-10-26", deadline_time="02:30")]},
            {"11": [dict(old_task(11), deadline_date="2025-03-30", deadline_time="02:30")]},
        ]:
            with self.subTest(data=data), self.assertRaises((ValueError, IntegrityError)):
                self.run_import(data)
            self.assertEqual(set(self.folder.iterdir()), {self.tasks, self.states})
            self.assertEqual(json.loads(self.tasks.read_text(encoding="utf-8")), data)
        self.states.write_text('{"11": {}, "11": {}}', encoding="utf-8")
        with self.assertRaises(ValueError):
            self.run_import({})
        self.assertFalse(self.output.exists())

    def test_rejects_invalid_draft_or_missing_export(self):
        self.states.write_text('{"11":{"state":"complete_waiting_comment"}}', encoding="utf-8")
        with self.assertRaises(ValueError):
            self.run_import({"11": [old_task(11)]})
        self.states.unlink()
        with self.assertRaises(FileNotFoundError):
            self.run_import({"11": [old_task(11)]})
        self.assertFalse(self.output.exists())

    def test_does_not_replace_existing_database(self):
        self.run_import({"11": [old_task(11)]})
        before = self.output.read_bytes()
        with self.assertRaises(FileExistsError):
            self.run_import({})
        self.assertEqual(self.output.read_bytes(), before)

    def test_does_not_remove_file_created_during_import(self):
        link = os.link

        def competing_write(src, dest):
            dest.write_bytes(b"other process")
            link(src, dest)

        with patch("scripts.import_main.os.link", competing_write), self.assertRaises(FileExistsError):
            self.run_import({})
        self.assertEqual(self.output.read_bytes(), b"other process")
