"""Rehearse a main JSON export in a new offline SQLite file. Never opens the bot DB."""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, date, datetime, time
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from sqlalchemy import URL, Connection, create_engine, insert
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import Base, Task, TaskHistory, TaskStatus, User


def require(valid: bool, message: str) -> None:
    if not valid:
        raise ValueError(message)


def unique_keys(pairs: list) -> dict:
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON key")
    return obj


def load_export(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    require(isinstance(data, dict), "Expected a map of Telegram IDs")
    for key in data:
        require(
            key.isascii() and key.isdigit() and not key.startswith("0") and int(key) < 2**63,
            "Invalid Telegram ID",
        )
    return data


def local_wall(value: datetime, zone: ZoneInfo) -> datetime:
    # SQLite stores V3 wall times without an offset. Refuse DST gaps and folds.
    local = value.astimezone(zone)
    require(
        local.utcoffset() == local.replace(fold=1 - local.fold).utcoffset(),
        "Ambiguous or nonexistent local time",
    )
    return local.replace(tzinfo=None)


def utc_timestamp(raw: str) -> datetime:
    value = datetime.fromisoformat(raw)
    require(value.tzinfo is not None, "Missing timestamp offset")
    return value.astimezone(UTC)


def deadline(row: dict, source: ZoneInfo, target: ZoneInfo) -> datetime | None:
    day, clock = row["deadline_date"], row["deadline_time"]
    if day is None:
        require(clock is None, "Deadline time without a date")
        return None
    hour = time.fromisoformat(clock) if clock is not None else time(23, 59)
    require(hour.tzinfo is None, "Unexpected deadline offset")
    wall = datetime.combine(date.fromisoformat(day), hour, source)
    local_wall(wall, source)
    return local_wall(wall, target)


def validate_draft(draft: dict) -> None:
    require(isinstance(draft, dict), "Invalid draft")
    state = draft.get("state")
    if state in ("complete_waiting_comment", "postpone_waiting_reason", "postpone_waiting_deadline"):
        require(type(draft.get("task_id")) is int and draft["task_id"] > 0, "Invalid draft task ID")
    else:
        require(state in ("add_waiting_text", "add_waiting_deadline"), "Unknown draft state")
    if state in ("add_waiting_deadline", "postpone_waiting_deadline"):
        text = draft.get("task_text" if state == "add_waiting_deadline" else "reason")
        require(isinstance(text, str) and bool(text.strip()), "Missing draft text")
    if "selected_deadline_date" in draft:
        date.fromisoformat(draft["selected_deadline_date"])


def save_task(
    db: Connection, user_id: int, telegram_id: int, row: dict, source: ZoneInfo, target: ZoneInfo
) -> int:
    require(
        isinstance(row, dict) and type(row["user_id"]) is int and row["user_id"] == telegram_id,
        "Task owner mismatch",
    )
    require(type(row["id"]) is int and 0 < row["id"] < 2**63, "Invalid task ID")
    require(row["status"] in ("active", "missed", "completed", "cancelled"), "Invalid task status")
    title = row["text"]
    require(isinstance(title, str) and bool(title.strip()), "Invalid task title")
    for key in ("completion_comment", "fail_reason"):
        require(row[key] is None or isinstance(row[key], str), "Invalid comment")
    # V3's SQLite server defaults are UTC. Deadlines and completion times use local wall time.
    created = utc_timestamp(row["created_at"])
    completed = (
        local_wall(utc_timestamp(row["completed_at"]), target) if row["completed_at"] is not None else None
    )
    require(row["status"] != "completed" or completed is not None, "Missing completion time")
    history = row["history"]
    require(
        isinstance(history, list) and bool(history) and history[0]["event"] == "created",
        "Missing creation event",
    )
    events = []
    for item in history:
        event = item["event"]
        require(event in ("created", "postponed", "completed", "missed", "cancelled"), "Unknown event")
        comment = None
        value = title if event == "created" else None
        if event == "postponed":
            comment = item["reason"]
            due = deadline(item, source, target)
            value = due.isoformat() if due else None
        elif event == "completed":
            comment = item["comment"]
        if event in ("postponed", "completed"):
            require(isinstance(comment, str), "Invalid event comment")
        events.append(
            {
                "event_type": event,
                "created_at": utc_timestamp(item["at"]),
                "comment": comment,
                "new_value": value,
            }
        )
    count = row["postponed_count"]
    require(
        type(count) is int and count == sum(e["event_type"] == "postponed" for e in events),
        "Postponement count does not match history",
    )
    task_id = db.execute(
        insert(Task).values(
            user_id=user_id,
            title=title[:500],
            description=title if len(title) > 500 else None,
            status=TaskStatus(row["status"]),
            created_at=created,
            updated_at=events[-1]["created_at"],
            deadline_at=deadline(row, source, target),
            completed_at=completed,
            completion_comment=row["completion_comment"],
            fail_reason=row["fail_reason"],
            postponed_count=count,
        )
    ).inserted_primary_key[0]
    db.execute(insert(TaskHistory), [dict(task_id=task_id, **event) for event in events])
    db.exec_driver_sql(
        "INSERT INTO legacy_tasks VALUES (?, ?, ?, ?)",
        (telegram_id, row["id"], task_id, json.dumps(row, ensure_ascii=False, allow_nan=False)),
    )
    return len(events)


def populate(db: Connection, tasks: dict, drafts: dict, source: ZoneInfo, target: ZoneInfo) -> dict:
    db.exec_driver_sql("PRAGMA foreign_keys = ON")
    Base.metadata.create_all(db)
    db.exec_driver_sql("""CREATE TABLE legacy_tasks (
        telegram_id INTEGER NOT NULL, legacy_task_id INTEGER NOT NULL,
        task_id INTEGER UNIQUE NOT NULL REFERENCES tasks(id), source_json TEXT NOT NULL,
        PRIMARY KEY (telegram_id, legacy_task_id))""")
    db.exec_driver_sql(
        "CREATE TABLE legacy_drafts (telegram_id INTEGER PRIMARY KEY, source_json TEXT NOT NULL)"
    )
    keys = tasks.keys() | drafts.keys()
    totals = {"users": len(keys), "tasks": 0, "events": 0, "drafts": len(drafts)}
    for key in sorted(keys):
        uid = int(key)
        user_id = db.execute(insert(User).values(telegram_id=uid, timezone=target.key)).inserted_primary_key[
            0
        ]
        rows = tasks.get(key, [])
        require(isinstance(rows, list), "Expected a list of tasks")
        for row in rows:
            totals["events"] += save_task(db, user_id, uid, row, source, target)
            totals["tasks"] += 1
        if key in drafts:
            draft = drafts[key]
            validate_draft(draft)
            db.exec_driver_sql(
                "INSERT INTO legacy_drafts VALUES (?, ?)",
                (uid, json.dumps(draft, ensure_ascii=False, allow_nan=False)),
            )
    return totals


def import_main(source: Path, output: Path, source_timezone: str, target_timezone: str) -> dict:
    require(output.suffix.lower() in {".sqlite", ".sqlite3", ".db"}, "Specify a new local SQLite file")
    output = output.parent.resolve(strict=True) / output.name
    require(not output.anchor.startswith(("//", "\\\\")), "Network destination not allowed")
    for suffix in ("", "-wal", "-shm", "-journal"):
        if os.path.lexists(str(output) + suffix):
            raise FileExistsError("Destination or SQLite sidecar exists")
    old_zone, new_zone = ZoneInfo(source_timezone), ZoneInfo(target_timezone)
    tasks = load_export(source / "tasks.json")
    drafts = load_export(source / "user_states.json")
    with TemporaryDirectory(dir=output.parent) as temp:
        staging = Path(temp) / "staging.sqlite"
        engine = create_engine(URL.create("sqlite", database=str(staging)))
        try:
            with engine.begin() as db:
                totals = populate(db, tasks, drafts, old_zone, new_zone)
        finally:
            engine.dispose()
        # Atomic, no replacement even if another process just created the target.
        os.link(staging, output)
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, required=True, help="Folder with tasks.json and user_states.json"
    )
    parser.add_argument("--output", type=Path, required=True, help="New local SQLite file")
    parser.add_argument("--source-timezone", required=True, help="Original main server IANA time zone")
    parser.add_argument("--target-timezone", required=True, help="SQLite bot TIMEZONE")
    try:
        print(json.dumps(import_main(**vars(parser.parse_args()))))
    except (KeyError, TypeError, ValueError, OverflowError, OSError, SQLAlchemyError) as error:
        # Driver exceptions and invalid values can include private task contents.
        parser.exit(1, f"Import failed ({type(error).__name__}). Check JSON, time zones and destination.\n")
