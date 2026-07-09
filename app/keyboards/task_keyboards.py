from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.utils.constants import CATEGORIES, DURATIONS, PRIORITIES, REMINDERS, TIME_OPTIONS


def category_kb() -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=label, callback_data=f"create:category:{key}")] for key, label in CATEGORIES.items()]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def priority_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=label, callback_data=f"create:priority:{key}") for key, label in PRIORITIES.items()]
        ]
    )


def duration_kb() -> InlineKeyboardMarkup:
    rows = []
    row = []
    for key, (label, _) in DURATIONS.items():
        row.append(InlineKeyboardButton(text=label, callback_data=f"create:duration:{key}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="Ввести вручную", callback_data="create:duration:manual")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def deadline_date_kb(prefix: str = "create") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Сегодня", callback_data=f"{prefix}:deadline:today"),
                InlineKeyboardButton(text="Завтра", callback_data=f"{prefix}:deadline:tomorrow"),
            ],
            [InlineKeyboardButton(text="На этой неделе", callback_data=f"{prefix}:deadline:week")],
            [InlineKeyboardButton(text="Выбрать дату", callback_data=f"{prefix}:deadline:calendar")],
            [InlineKeyboardButton(text="Без дедлайна", callback_data=f"{prefix}:deadline:none")],
        ]
    )


def deadline_time_kb(selected_date: str, prefix: str = "create") -> InlineKeyboardMarkup:
    rows = []
    row = []
    for value in TIME_OPTIONS:
        row.append(InlineKeyboardButton(text=value, callback_data=f"{prefix}:time:{selected_date}:{value}"))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="Без времени", callback_data=f"{prefix}:time:{selected_date}:none")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def reminder_kb(prefix: str = "create") -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=label, callback_data=f"{prefix}:reminder:{key}")] for key, (label, _) in REMINDERS.items()]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def task_actions_kb(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Выполнено", callback_data=f"task:done:{task_id}"),
                InlineKeyboardButton(text="🔁 Перенести", callback_data=f"task:postpone:{task_id}"),
            ],
            [
                InlineKeyboardButton(text="✏️ Изменить", callback_data=f"task:edit:{task_id}"),
                InlineKeyboardButton(text="❌ Отменить", callback_data=f"task:cancel:{task_id}"),
            ],
        ]
    )


def cancel_confirm_kb(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Да, отменить", callback_data=f"task:cancel_yes:{task_id}")],
            [InlineKeyboardButton(text="Нет", callback_data="menu:active")],
        ]
    )


def overdue_actions_kb(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Да, закончил", callback_data=f"task:done:{task_id}")],
            [InlineKeyboardButton(text="❌ Нет, перенести", callback_data=f"task:postpone:{task_id}")],
        ]
    )


def hourly_check_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Да, добавить план", callback_data="menu:create")],
            [InlineKeyboardButton(text="✅ Нет, всё под контролем", callback_data="hourly:ok")],
            [InlineKeyboardButton(text="📋 Показать задачи", callback_data="menu:active")],
        ]
    )
