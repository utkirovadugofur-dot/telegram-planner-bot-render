from __future__ import annotations

import json
from pathlib import Path
from threading import Lock


class TaskStorage:
    def __init__(self, file_path: str = "data/tasks.json") -> None:
        self.file_path = Path(file_path)
        self._lock = Lock()
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.file_path.exists():
            self._write({})

    def add_task(self, user_id: int, task: str) -> int:
        with self._lock:
            data = self._read()
            key = str(user_id)
            data.setdefault(key, []).append(task)
            self._write(data)
            return len(data[key])

    def list_tasks(self, user_id: int) -> list[str]:
        with self._lock:
            return list(self._read().get(str(user_id), []))

    def clear_tasks(self, user_id: int) -> int:
        with self._lock:
            data = self._read()
            key = str(user_id)
            count = len(data.get(key, []))
            data[key] = []
            self._write(data)
            return count

    def _read(self) -> dict[str, list[str]]:
        try:
            with self.file_path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {}

        if not isinstance(data, dict):
            return {}
        return data

    def _write(self, data: dict[str, list[str]]) -> None:
        with self.file_path.open("w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
