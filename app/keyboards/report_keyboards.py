from aiogram.types import InlineKeyboardMarkup

from app.keyboards.main_menu import button, home_row, keyboard


def report_menu_kb() -> InlineKeyboardMarkup:
    return keyboard(
        [button("Сегодня", "report:today"), button("7 дней", "report:week"), button("Месяц", "report:month")],
        [button("Диаграммы", "menu:charts")],
        home_row(),
    )


def chart_menu_kb() -> InlineKeyboardMarkup:
    return keyboard(
        [button("Выполнено за 7 дней", "chart:daily")],
        [button("По статусам", "chart:status")],
        [button("По категориям", "chart:category")],
        [button("По приоритетам", "chart:priority")],
        [button("К отчёту", "menu:report"), *home_row()],
    )
