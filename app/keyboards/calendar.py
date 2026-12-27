from __future__ import annotations

import calendar
from datetime import date

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.keyboards.main_menu import button, home_row
from app.utils.datetime_utils import today_local


def calendar_kb(year: int | None = None, month: int | None = None, prefix: str = "create") -> InlineKeyboardMarkup:
    current = today_local()
    year = year or current.year
    month = month or current.month
    prev_year, prev_month = shift_month(year, month, -1)
    next_year, next_month = shift_month(year, month, 1)
    prev_allowed = date(prev_year, prev_month, 1) >= date(current.year, current.month, 1)

    rows = [
        [
            InlineKeyboardButton(text="← Пред. месяц", callback_data=f"{prefix}:cal:{prev_year}:{prev_month}" if prev_allowed else "ignore"),
            InlineKeyboardButton(text=f"{month:02d}.{year}", callback_data="ignore"),
            InlineKeyboardButton(text="След. месяц →", callback_data=f"{prefix}:cal:{next_year}:{next_month}"),
        ],
        [InlineKeyboardButton(text=day, callback_data="ignore") for day in ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]],
    ]

    for week in calendar.Calendar(firstweekday=0).monthdatescalendar(year, month):
        row = []
        for day in week:
            if day.month != month:
                row.append(InlineKeyboardButton(text="·", callback_data="ignore"))
            elif day < current:
                row.append(InlineKeyboardButton(text=f"({day.day})", callback_data="ignore"))
            else:
                row.append(InlineKeyboardButton(text=str(day.day), callback_data=f"{prefix}:day:{day.isoformat()}"))
        rows.append(row)
    rows.append([button("К выбору срока", f"{prefix}:back"), *home_row()])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    month += delta
    if month < 1:
        return year - 1, 12
    if month > 12:
        return year + 1, 1
    return year, month
