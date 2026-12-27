from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def button(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def keyboard(*rows: list[InlineKeyboardButton]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=list(rows))


def home_row() -> list[InlineKeyboardButton]:
    return [button("В меню", "menu:home")]


def main_menu_kb() -> InlineKeyboardMarkup:
    return keyboard(
        [button("＋ Добавить задачу", "menu:create")],
        [button("Сегодня", "list:today:0"), button("Все задачи", "menu:active")],
        [button("Продуктивность", "menu:report"), button("Настройки", "menu:settings")],
    )


def settings_kb(enabled: bool) -> InlineKeyboardMarkup:
    label = "Выключить опросы" if enabled else "Включить опросы"
    return keyboard(
        [button(label, f"settings:hourly:{int(not enabled)}")],
        [button("Помощь", "menu:help")],
        home_row(),
    )
