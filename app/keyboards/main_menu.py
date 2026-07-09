from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Создать план", callback_data="menu:create")],
            [
                InlineKeyboardButton(text="📋 Активные задачи", callback_data="menu:active"),
                InlineKeyboardButton(text="⏰ Ближайшие дедлайны", callback_data="menu:deadlines"),
            ],
            [
                InlineKeyboardButton(text="📊 Отчёт", callback_data="menu:report"),
                InlineKeyboardButton(text="📈 Диаграммы", callback_data="menu:charts"),
            ],
            [InlineKeyboardButton(text="⚙️ Настройки", callback_data="menu:settings")],
        ]
    )


def post_create_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📋 Мои задачи", callback_data="menu:active")],
            [InlineKeyboardButton(text="➕ Создать ещё", callback_data="menu:create")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="menu:home")],
        ]
    )


def settings_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🌍 Часовой пояс", callback_data="settings:timezone")],
            [InlineKeyboardButton(text="🔔 Напоминания", callback_data="settings:reminders")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="menu:home")],
        ]
    )
