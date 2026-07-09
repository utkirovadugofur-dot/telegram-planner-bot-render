from __future__ import annotations

import calendar
from datetime import date

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.utils import TIME_OPTIONS, today


def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Добавить задачу", callback_data="menu:add")],
            [InlineKeyboardButton(text="📋 Мои задачи", callback_data="menu:list"), InlineKeyboardButton(text="📊 Отчёт", callback_data="menu:report")],
            [InlineKeyboardButton(text="➕ Быстрая задача", callback_data="menu:quick"), InlineKeyboardButton(text="🧹 Очистить задачи", callback_data="menu:clear")],
            [InlineKeyboardButton(text="⚙️ Помощь", callback_data="menu:help")],
        ]
    )


def deadline_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Сегодня", callback_data="deadline:today"), InlineKeyboardButton(text="Завтра", callback_data="deadline:tomorrow")],
            [InlineKeyboardButton(text="На этой неделе", callback_data="deadline:week")],
            [InlineKeyboardButton(text="Выбрать дату", callback_data="deadline:calendar")],
            [InlineKeyboardButton(text="Без дедлайна", callback_data="deadline:none")],
        ]
    )


def time_kb(selected_date: str) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for value in TIME_OPTIONS:
        row.append(InlineKeyboardButton(text=value, callback_data=f"time:{selected_date}:{value}"))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="Без времени", callback_data=f"time:{selected_date}:none")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def task_actions_kb(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Выполнено", callback_data=f"task:done:{task_id}"),
                InlineKeyboardButton(text="🔁 Перенести", callback_data=f"task:postpone:{task_id}"),
            ],
            [InlineKeyboardButton(text="❌ Отменить", callback_data=f"task:cancel:{task_id}")],
        ]
    )


def cancel_confirm_kb(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Да, отменить", callback_data=f"task:cancel_yes:{task_id}")],
            [InlineKeyboardButton(text="Нет", callback_data="menu:list")],
        ]
    )


def overdue_kb(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Да, закончил", callback_data=f"task:done:{task_id}")],
            [InlineKeyboardButton(text="❌ Нет, перенести", callback_data=f"task:postpone:{task_id}")],
        ]
    )


def report_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 Сегодня", callback_data="report:daily"),
                InlineKeyboardButton(text="📊 Неделя", callback_data="report:weekly"),
                InlineKeyboardButton(text="📊 Месяц", callback_data="report:monthly"),
            ],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="menu:home")],
        ]
    )


def calendar_kb(year: int | None = None, month: int | None = None) -> InlineKeyboardMarkup:
    current = today()
    year = year or current.year
    month = month or current.month
    first = date(year, month, 1)
    prev_month = shift_month(year, month, -1)
    next_month = shift_month(year, month, 1)
    prev_allowed = first > date(current.year, current.month, 1)

    rows = [
        [
            InlineKeyboardButton(text="← Пред. месяц", callback_data=f"cal:{prev_month[0]}:{prev_month[1]}" if prev_allowed else "ignore"),
            InlineKeyboardButton(text=f"{month:02d}.{year}", callback_data="ignore"),
            InlineKeyboardButton(text="След. месяц →", callback_data=f"cal:{next_month[0]}:{next_month[1]}"),
        ],
        [InlineKeyboardButton(text=name, callback_data="ignore") for name in ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]],
    ]

    for week in calendar.Calendar(firstweekday=0).monthdatescalendar(year, month):
        row = []
        for day in week:
            if day.month != month:
                row.append(InlineKeyboardButton(text=" ", callback_data="ignore"))
                continue
            if day < current:
                row.append(InlineKeyboardButton(text=f"({day.day})", callback_data="ignore"))
                continue
            row.append(InlineKeyboardButton(text=str(day.day), callback_data=f"day:{day.isoformat()}"))
        rows.append(row)

    rows.append([InlineKeyboardButton(text="Без дедлайна", callback_data="deadline:none")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    month += delta
    if month < 1:
        return year - 1, 12
    if month > 12:
        return year + 1, 1
    return year, month
