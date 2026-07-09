from aiogram import Router
from aiogram.types import Message

from app.keyboards.main_menu import main_menu_kb


router = Router()


@router.message()
async def fallback(message: Message) -> None:
    await message.answer(
        "Я пока не понял действие.\n\n"
        "Выбери кнопку ниже или используй:\n"
        "/add — создать план\n"
        "/list — активные задачи\n"
        "/report — отчёт",
        reply_markup=main_menu_kb(),
    )
