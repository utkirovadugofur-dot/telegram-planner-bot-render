from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from threading import Lock
from typing import Any


class JsonStore:
    def __init__(self, file_path: str, default: dict[str, Any] | None = None) -> None:
        self.file_path = Path(file_path)
        self.default = default or {}
        self._lock = Lock()
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.file_path.exists():
            self._write_unlocked(deepcopy(self.default))

    def read(self) -> dict[str, Any]:
        with self._lock:
            return self._read_unlocked()

    def write(self, data: dict[str, Any]) -> None:
        with self._lock:
            self._write_unlocked(data)

    def update(self, callback):
        with self._lock:
            data = self._read_unlocked()
            result = callback(data)
            self._write_unlocked(data)
            return result

    def _read_unlocked(self) -> dict[str, Any]:
        try:
            with self.file_path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except (json.JSONDecodeError, FileNotFoundError):
            data = deepcopy(self.default)

        return data if isinstance(data, dict) else deepcopy(self.default)

    def _write_unlocked(self, data: dict[str, Any]) -> None:
        with self.file_path.open("w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)


class TaskStorage:
    def __init__(
        self,
        tasks_path: str = "data/tasks.json",
        states_path: str = "data/user_states.json",
    ) -> None:
        self.tasks = JsonStore(tasks_path)
        self.states = JsonStore(states_path)

    def create_task(self, user_id: int, text: str, deadline_date: str | None, deadline_time: str | None) -> dict[str, Any]:
        def mutate(data: dict[str, Any]) -> dict[str, Any]:
            key = str(user_id)
            user_tasks = data.setdefault(key, [])
            task = {
                "id": self._next_id(user_tasks),
                "user_id": user_id,
                "text": text,
                "status": "active",
                "created_at": now_iso(),
                "deadline_date": deadline_date,
                "deadline_time": deadline_time,
                "completed_at": None,
                "completion_comment": None,
                "fail_reason": None,
                "postponed_count": 0,
                "history": [{"event": "created", "at": now_iso()}],
            }
            user_tasks.append(task)
            return deepcopy(task)

        return self.tasks.update(mutate)

    def list_user_tasks(self, user_id: int) -> list[dict[str, Any]]:
        return deepcopy(self.tasks.read().get(str(user_id), []))

    def list_all_tasks(self) -> dict[str, list[dict[str, Any]]]:
        return deepcopy(self.tasks.read())

    def get_task(self, user_id: int, task_id: int) -> dict[str, Any] | None:
        for task in self.list_user_tasks(user_id):
            if task["id"] == task_id:
                return task
        return None

    def active_tasks(self, user_id: int) -> list[dict[str, Any]]:
        return [task for task in self.list_user_tasks(user_id) if task["status"] == "active"]

    def clear_user_tasks(self, user_id: int) -> int:
        def mutate(data: dict[str, Any]) -> int:
            key = str(user_id)
            count = len(data.get(key, []))
            data[key] = []
            return count

        return self.tasks.update(mutate)

    def update_task(self, user_id: int, task_id: int, updates: dict[str, Any], event: dict[str, Any] | None = None) -> dict[str, Any] | None:
        def mutate(data: dict[str, Any]) -> dict[str, Any] | None:
            for task in data.get(str(user_id), []):
                if task["id"] == task_id:
                    task.update(updates)
                    if event:
                        task.setdefault("history", []).append({"at": now_iso(), **event})
                    return deepcopy(task)
            return None

        return self.tasks.update(mutate)

    def postpone_task(self, user_id: int, task_id: int, reason: str, deadline_date: str | None, deadline_time: str | None) -> dict[str, Any] | None:
        def mutate(data: dict[str, Any]) -> dict[str, Any] | None:
            for task in data.get(str(user_id), []):
                if task["id"] == task_id:
                    task["status"] = "active"
                    task["fail_reason"] = reason
                    task["deadline_date"] = deadline_date
                    task["deadline_time"] = deadline_time
                    task["postponed_count"] = int(task.get("postponed_count", 0)) + 1
                    task.setdefault("history", []).append(
                        {
                            "event": "postponed",
                            "at": now_iso(),
                            "reason": reason,
                            "deadline_date": deadline_date,
                            "deadline_time": deadline_time,
                        }
                    )
                    return deepcopy(task)
            return None

        return self.tasks.update(mutate)

    def set_state(self, user_id: int, state: dict[str, Any]) -> None:
        def mutate(data: dict[str, Any]) -> None:
            data[str(user_id)] = state

        self.states.update(mutate)

    def get_state(self, user_id: int) -> dict[str, Any] | None:
        state = self.states.read().get(str(user_id))
        return deepcopy(state) if isinstance(state, dict) else None

    def clear_state(self, user_id: int) -> None:
        def mutate(data: dict[str, Any]) -> None:
            data.pop(str(user_id), None)

        self.states.update(mutate)

    @staticmethod
    def _next_id(tasks: list[dict[str, Any]]) -> int:
        return max((int(task.get("id", 0)) for task in tasks), default=0) + 1


def now_iso() -> str:
    from datetime import datetime

    return datetime.now().astimezone().replace(microsecond=0).isoformat()
