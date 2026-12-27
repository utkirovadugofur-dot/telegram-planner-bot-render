from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup

from app.db.models import Task, TaskStatus
from app.keyboards.main_menu import button, home_row, keyboard
from app.utils.constants import (
    CATEGORIES,
    DURATIONS,
    PRIORITIES,
    REMINDERS,
    TIME_OPTIONS,
)
from app.utils.datetime_utils import now_local, to_local

SCOPES = {
    "all": "Открытые задачи",
    "today": "До конца дня",
    "late": "Просрочено",
    "later": "С завтрашнего дня",
    "inbox": "Без срока",
    "history": "История",
}


def category_kb() -> InlineKeyboardMarkup:
    choices = [button(label, f"create:category:{key}") for key, label in CATEGORIES.items()]
    return keyboard(*[choices[i : i + 2] for i in range(0, len(choices), 2)], home_row())


def priority_kb() -> InlineKeyboardMarkup:
    choices = [button(label, f"create:priority:{key}") for key, label in PRIORITIES.items()]
    return keyboard(choices[:2], choices[2:], home_row())


def duration_kb() -> InlineKeyboardMarkup:
    choices = [button(label, f"create:duration:{key}") for key, (label, _) in DURATIONS.items()]
    return keyboard(
        choices[:3],
        choices[3:],
        [button("Своё время", "create:duration:manual"), button("Пропустить", "create:duration:skip")],
        home_row(),
    )


def deadline_date_kb(prefix: str = "create") -> InlineKeyboardMarkup:
    rows = [
        [button("Сегодня", f"{prefix}:deadline:today"), button("Завтра", f"{prefix}:deadline:tomorrow")],
        [
            button("Через неделю", f"{prefix}:deadline:week"),
            button("Календарь", f"{prefix}:deadline:calendar"),
        ],
    ]
    if prefix == "create":
        rows.insert(0, [button("Сохранить без срока", "create:deadline:none")])
        rows.append([button("Категория, приоритет и длительность", "create:details")])
    else:
        rows.append([button("Указать причину", "postpone:reason")])
    return keyboard(*rows, home_row())


def deadline_time_kb(selected_date: str, prefix: str = "create") -> InlineKeyboardMarkup:
    now = now_local()
    choices = [
        button(value, f"{prefix}:time:{selected_date}:{value}")
        for value in [*TIME_OPTIONS, "23:59"]
        if selected_date > now.date().isoformat() or value > now.strftime("%H:%M")
    ]
    return keyboard(
        *[choices[i : i + 4] for i in range(0, len(choices), 4)],
        [button("Другая дата", f"{prefix}:back")],
        home_row(),
    )


def reminder_kb(prefix: str = "create") -> InlineKeyboardMarkup:
    choices = [button(label, f"{prefix}:reminder:{key}") for key, (label, _) in REMINDERS.items()]
    return keyboard(
        choices[:2],
        choices[2:4],
        [choices[4]],
        [choices[5]],
        [button("Другая дата", f"{prefix}:back")],
        home_row(),
    )


def task_actions_kb(
    task_id: int, back: str = "list:all:0", *, scheduled: bool = True
) -> InlineKeyboardMarkup:
    context = "" if back == "list:all:0" else ":" + back.removeprefix("list:")
    return keyboard(
        [
            button("✓ Готово", f"task:finish:{task_id}{context}"),
            button("Перенести" if scheduled else "Задать срок", f"task:postpone:{task_id}{context}"),
        ],
        [button("Завершить с комментарием", f"task:comment:{task_id}{context}")],
        [
            button("Переименовать", f"task:edit:{task_id}{context}"),
            button("Отменить", f"task:cancel:{task_id}{context}"),
        ],
        [button("К списку", back), button("В меню", "menu:home")],
    )


def task_list_actions_kb(tasks: list[Task], scope: str, page: int, more: bool) -> InlineKeyboardMarkup:
    rows = []
    now = now_local()
    for task in tasks:
        due = to_local(task.deadline_at)
        if scope == "history":
            label = "Готово" if task.status == TaskStatus.completed else "Отменено"
        elif task.status == TaskStatus.missed or (due and due <= now):
            label = "Просрочено"
        elif not due:
            label = "Без срока"
        else:
            label = due.strftime("%H:%M" if due.date() == now.date() else "%d.%m %H:%M")
        title = " ".join(task.title.split())
        if len(title) > 31:
            title = title[:30] + "…"
        rows.append([button(f"{label} · {title}", f"open:{task.id}:{scope}:{page}")])
    pager = []
    if page:
        pager.append(button("← Назад", f"list:{scope}:{page - 1}"))
    if more:
        pager.append(button("Дальше →", f"list:{scope}:{page + 1}"))
    if pager:
        rows.append(pager)
    return keyboard(
        *rows,
        [button("Все", "list:all:0"), button("Сегодня", "list:today:0"), button("Позже", "list:later:0")],
        [button("Просрочено", "list:late:0"), button("Без срока", "list:inbox:0")],
        [button("＋ Добавить", "menu:create"), button("История", "list:history:0")],
        home_row(),
    )


def cancel_confirm_kb(task_id: int, back: str) -> InlineKeyboardMarkup:
    return keyboard(
        [button("Отменить задачу", f"task:cancel_yes:{task_id}")],
        [button("Оставить задачу", f"open:{task_id}:{back}")],
    )


def overdue_actions_kb(task_id: int) -> InlineKeyboardMarkup:
    return keyboard(
        [button("✓ Готово", f"notice:finish:{task_id}"), button("Открыть задачу", f"notice:open:{task_id}")]
    )
