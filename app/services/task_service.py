from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from aiogram.types import User as TelegramUser
from sqlalchemy import and_, case, func, insert, select, update
from sqlalchemy.orm import Session

from app.db.database import get_session
from app.db.models import Task, TaskHistory, TaskPriority, TaskStatus, User, UserState
from app.services.report_service import overdue_filter
from app.utils.datetime_utils import now_local, to_local

OPEN = (TaskStatus.active, TaskStatus.missed)
PAGE_SIZE = 5


class TaskService:
    def __init__(self, session: Session | None = None) -> None:
        self.session = session or get_session()
        self._owns_session = session is None

    def close(self) -> None:
        if self._owns_session:
            self.session.close()

    def ensure_user(self, tg_user: TelegramUser) -> User:
        user = self.session.scalar(select(User).where(User.telegram_id == tg_user.id))
        if user:
            user.username = tg_user.username
            user.first_name = tg_user.first_name
            self.session.commit()
            return user

        user = User(telegram_id=tg_user.id, username=tg_user.username, first_name=tg_user.first_name)
        self.session.add(user)
        self.session.commit()
        return user

    def create_task(self, user: User, data: dict[str, Any]) -> Task:
        task = Task(
            user_id=user.id,
            title=data["title"],
            description=data.get("description"),
            category=data.get("category", "other"),
            priority=TaskPriority(data.get("priority", "low")),
            status=TaskStatus.active,
            estimated_minutes=data.get("estimated_minutes"),
            deadline_at=data.get("deadline_at"),
            reminder_at=data.get("reminder_at"),
        )
        self.session.add(task)
        self.session.flush()
        self.add_history(task.id, "created", new_value=task.title)
        return task

    def agenda_counts(self, user: User) -> tuple[int, int, int]:
        now = now_local()
        tomorrow = now.replace(hour=0, minute=0, second=0) + timedelta(days=1)
        total, today, late = self.session.execute(
            select(
                func.count(),
                func.count().filter(
                    Task.status == TaskStatus.active, Task.deadline_at > now, Task.deadline_at < tomorrow
                ),
                func.count().filter(overdue_filter(now)),
            ).where(Task.user_id == user.id, Task.status.in_(OPEN))
        ).one()
        self.session.commit()
        return total, today, late

    def task_page(self, user: User, scope: str, page: int) -> tuple[list[Task], bool]:
        now = now_local()
        tomorrow = now.replace(hour=0, minute=0, second=0) + timedelta(days=1)
        filters = {
            "all": Task.status.in_(OPEN),
            "today": and_(
                Task.status == TaskStatus.active, Task.deadline_at > now, Task.deadline_at < tomorrow
            ),
            "late": overdue_filter(now),
            "later": and_(Task.status == TaskStatus.active, Task.deadline_at >= tomorrow),
            "inbox": and_(Task.status == TaskStatus.active, Task.deadline_at.is_(None)),
            "history": Task.status.in_([TaskStatus.completed, TaskStatus.cancelled]),
        }
        stmt = select(Task).where(Task.user_id == user.id, filters[scope])
        if scope == "history":
            stmt = stmt.order_by(Task.updated_at.desc(), Task.id.desc())
        else:
            priority = case({p: i for i, p in enumerate(TaskPriority)}, value=Task.priority)
            stmt = stmt.order_by(
                Task.deadline_at.is_(None), Task.deadline_at, priority.desc(), Task.id.desc()
            )
        tasks = list(self.session.scalars(stmt.offset(page * PAGE_SIZE).limit(PAGE_SIZE + 1)))
        self.session.commit()
        return tasks[:PAGE_SIZE], len(tasks) > PAGE_SIZE

    def get_task_for_user(self, user: User, task_id: int) -> Task | None:
        return self.session.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))

    def rename_task(self, task: Task, title: str) -> None:
        if task.status not in OPEN or title == task.title:
            return
        old = task.title
        task.title = title
        self.add_history(task.id, "renamed", old_value=old, new_value=title)

    def complete_task(self, task: Task, comment: str | None = None) -> Task:
        if task.status not in OPEN:
            return task
        task.status = TaskStatus.completed
        task.completed_at = now_local()
        task.completion_comment = comment
        self.add_history(task.id, "completed", comment=comment, commit=False)
        self.session.commit()
        return task

    def postpone_task(
        self, task: Task, reason: str, deadline_at: datetime | None, reminder_at: datetime | None
    ) -> Task:
        if task.status not in OPEN:
            return task
        old = to_local(task.deadline_at)
        event = "scheduled" if old is None else "postponed"
        if old == to_local(deadline_at):
            event = "reminder_changed"
        task.status = TaskStatus.active
        if event == "postponed":
            task.fail_reason = reason
            task.postponed_count += 1
        task.deadline_at = deadline_at
        task.reminder_at = reminder_at
        self.add_history(
            task.id,
            event,
            old_value=str(old) if old else None,
            new_value=str(deadline_at),
            comment=reason,
            commit=False,
        )
        self.session.commit()
        return task

    def cancel_task(self, task: Task) -> Task:
        if task.status not in OPEN:
            return task
        old = task.status.value
        task.status = TaskStatus.cancelled
        self.add_history(task.id, "cancelled", old_value=old, new_value="cancelled", commit=False)
        self.session.commit()
        return task

    def remember_active_menu(self, user: User, chat_id: int | None, message_id: int | None) -> None:
        if chat_id is None or message_id is None:
            return
        if user.active_menu_chat_id != chat_id or user.active_menu_message_id != message_id:
            user.active_window_version = (user.active_window_version or 0) + 1
        user.active_menu_chat_id = chat_id
        user.active_menu_message_id = message_id
        self.session.commit()

    def clear_active_menu(self, user: User) -> None:
        user.active_menu_chat_id = None
        user.active_menu_message_id = None
        user.active_window_version = (user.active_window_version or 0) + 1
        self.session.commit()

    def remember_temporary_media(self, user: User, message_id: int | None) -> None:
        user.temporary_media_message_id = message_id
        self.session.commit()

    def add_history(
        self,
        task_id: int,
        event_type: str,
        old_value: str | None = None,
        new_value: str | None = None,
        comment: str | None = None,
        commit: bool = True,
    ) -> None:
        self.session.add(
            TaskHistory(
                task_id=task_id,
                event_type=event_type,
                old_value=old_value,
                new_value=new_value,
                comment=comment,
            )
        )
        if commit:
            self.session.commit()

    def get_state(self, user: User) -> tuple[str, dict[str, Any]] | None:
        row = self.session.get(UserState, user.id)
        if not row:
            return None
        payload = self._decode_payload(row.payload)
        for key in ("deadline_at", "reminder_at"):
            if isinstance(payload.get(key), str):
                try:
                    payload[key] = datetime.fromisoformat(payload[key])
                except ValueError:
                    payload[key] = None
        return row.state, payload

    def set_state(self, user: User, state: str, payload: dict[str, Any] | None = None) -> None:
        row = self.session.get(UserState, user.id)
        if not row:
            row = UserState(user_id=user.id, state=state, payload="{}")
            self.session.add(row)
        row.state = state
        row.payload = json.dumps(payload or {}, ensure_ascii=False, default=str)
        self.session.commit()

    def clear_state(self, user: User, *, commit: bool = True) -> None:
        row = self.session.get(UserState, user.id)
        if row:
            payload = self._decode_payload(row.payload)
            active_payload = {
                key: payload[key] for key in ("active_chat_id", "active_message_id") if key in payload
            }
            if active_payload:
                row.state = "idle"
                row.payload = json.dumps(active_payload, ensure_ascii=False)
            else:
                self.session.delete(row)
        if commit:
            self.session.commit()

    @staticmethod
    def _decode_payload(raw: str) -> dict[str, Any]:
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {}
        return payload if isinstance(payload, dict) else {}

    def archive_open(self, user: User, last_id: int) -> int:
        ids = self.session.scalars(
            update(Task)
            .where(Task.user_id == user.id, Task.status.in_(OPEN), Task.id <= last_id)
            .values(status=TaskStatus.cancelled)
            .returning(Task.id)
        ).all()
        if ids:
            self.session.execute(
                insert(TaskHistory),
                [{"task_id": task_id, "event_type": "cancelled", "comment": "/clear"} for task_id in ids],
            )
        self.session.commit()
        return len(ids)
