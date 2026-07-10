from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from aiogram.types import User as TelegramUser
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.database import get_session
from app.db.models import PlanCheckLog, ReminderLog, Task, TaskHistory, TaskPriority, TaskStatus, User, UserState
from app.utils.datetime_utils import now_local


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
        self.session.refresh(user)
        return user

    def all_users(self) -> list[User]:
        return list(self.session.scalars(select(User)).all())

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
        self.session.commit()
        self.session.refresh(task)
        self.add_history(task.id, "created", new_value=task.title)
        return task

    def active_tasks(self, user: User) -> list[Task]:
        stmt = (
            select(Task)
            .where(Task.user_id == user.id, Task.status == TaskStatus.active)
            .order_by(Task.priority.desc(), Task.deadline_at.is_(None), Task.deadline_at)
        )
        return list(self.session.scalars(stmt).all())

    def upcoming_tasks(self, user: User) -> list[Task]:
        stmt = (
            select(Task)
            .where(Task.user_id == user.id, Task.status == TaskStatus.active, Task.deadline_at.is_not(None))
            .order_by(Task.deadline_at)
            .limit(10)
        )
        return list(self.session.scalars(stmt).all())

    def get_task_for_user(self, user: User, task_id: int) -> Task | None:
        return self.session.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))

    def complete_task(self, task: Task, comment: str) -> Task:
        if task.status == TaskStatus.completed:
            return task
        task.status = TaskStatus.completed
        task.completed_at = now_local()
        task.completion_comment = comment
        self.add_history(task.id, "completed", comment=comment, commit=False)
        self.session.commit()
        self.session.refresh(task)
        return task

    def mark_missed(self, task: Task) -> Task:
        old = task.status.value
        task.status = TaskStatus.missed
        self.add_history(task.id, "missed", old_value=old, new_value="missed", commit=False)
        self.session.commit()
        self.session.refresh(task)
        return task

    def postpone_task(self, task: Task, reason: str, deadline_at: datetime | None, reminder_at: datetime | None) -> Task:
        if task.status == TaskStatus.cancelled:
            return task
        old_deadline = str(task.deadline_at)
        task.status = TaskStatus.active
        task.fail_reason = reason
        task.deadline_at = deadline_at
        task.reminder_at = reminder_at
        task.postponed_count += 1
        self.add_history(
            task.id,
            "postponed",
            old_value=old_deadline,
            new_value=str(deadline_at),
            comment=reason,
            commit=False,
        )
        self.session.commit()
        self.session.refresh(task)
        return task

    def cancel_task(self, task: Task) -> Task:
        if task.status == TaskStatus.cancelled:
            return task
        old = task.status.value
        task.status = TaskStatus.cancelled
        self.add_history(task.id, "cancelled", old_value=old, new_value="cancelled", commit=False)
        self.session.commit()
        self.session.refresh(task)
        return task

    def remember_hourly_response(self, user: User, response: str) -> None:
        hour_key = now_local().strftime("%Y-%m-%d %H")
        row = self.session.scalar(
            select(PlanCheckLog).where(
                PlanCheckLog.user_id == user.id,
                PlanCheckLog.check_type == hour_key,
            )
        )
        if not row:
            row = PlanCheckLog(user_id=user.id, check_type=hour_key)
            self.session.add(row)
        row.response = response
        self.session.commit()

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

    def clear_state(self, user: User) -> None:
        row = self.session.get(UserState, user.id)
        if row:
            payload = self._decode_payload(row.payload)
            active_payload = {
                key: payload[key]
                for key in ("active_chat_id", "active_message_id")
                if key in payload
            }
            if active_payload:
                row.state = "idle"
                row.payload = json.dumps(active_payload, ensure_ascii=False)
            else:
                self.session.delete(row)
            self.session.commit()

    def remember_active_message(self, user: User, chat_id: int | None, message_id: int | None) -> None:
        self.remember_active_menu(user, chat_id, message_id)
        if chat_id is None or message_id is None:
            return
        row = self.session.get(UserState, user.id)
        if not row:
            row = UserState(user_id=user.id, state="idle", payload="{}")
            self.session.add(row)
        payload = self._decode_payload(row.payload)
        payload["active_chat_id"] = chat_id
        payload["active_message_id"] = message_id
        row.payload = json.dumps(payload, ensure_ascii=False, default=str)
        self.session.commit()

    @staticmethod
    def _decode_payload(raw: str) -> dict[str, Any]:
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {}
        return payload if isinstance(payload, dict) else {}

    def clear_user_tasks(self, user: User) -> int:
        tasks = list(self.session.scalars(select(Task).where(Task.user_id == user.id)).all())
        count = len(tasks)
        task_ids = [task.id for task in tasks]
        if task_ids:
            self.session.execute(delete(TaskHistory).where(TaskHistory.task_id.in_(task_ids)))
            self.session.execute(delete(ReminderLog).where(ReminderLog.task_id.in_(task_ids)))
        for task in tasks:
            self.session.delete(task)
        self.session.commit()
        return count


def with_service(func):
    async def wrapper(*args, **kwargs):
        service = TaskService()
        try:
            return await func(*args, service=service, **kwargs)
        finally:
            service.close()

    return wrapper
