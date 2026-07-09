from __future__ import annotations

from aiogram import Bot

from app.keyboards import overdue_kb
from app.storage import TaskStorage
from app.utils import h, is_overdue


async def check_overdue_tasks(storage: TaskStorage, bot: Bot, user_id: int | None = None) -> dict[str, int]:
    checked = 0
    notified = 0
    all_tasks = storage.list_all_tasks()

    for raw_user_id, tasks in all_tasks.items():
        if user_id is not None and int(raw_user_id) != user_id:
            continue
        for task in tasks:
            checked += 1
            if not is_overdue(task):
                continue

            updated = storage.update_task(
                int(raw_user_id),
                int(task["id"]),
                {"status": "missed"},
                {"event": "missed"},
            )
            if not updated:
                continue

            await bot.send_message(
                int(raw_user_id),
                f"Время по задаче вышло:\n{h(task['text'])}\n\nТы закончил задачу?",
                reply_markup=overdue_kb(int(task["id"])),
            )
            notified += 1

    return {"checked": checked, "notified": notified}
