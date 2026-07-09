from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def report_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 Сегодня", callback_data="report:today"),
                InlineKeyboardButton(text="📊 Неделя", callback_data="report:week"),
                InlineKeyboardButton(text="📊 Месяц", callback_data="report:month"),
            ],
            [InlineKeyboardButton(text="📈 Диаграмма", callback_data="menu:charts")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="menu:home")],
        ]
    )


def chart_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📊 По статусам", callback_data="chart:status")],
            [InlineKeyboardButton(text="🧩 По категориям", callback_data="chart:category")],
            [InlineKeyboardButton(text="📅 За 7 дней", callback_data="chart:daily")],
            [InlineKeyboardButton(text="🔥 По приоритетам", callback_data="chart:priority")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="menu:home")],
        ]
    )
