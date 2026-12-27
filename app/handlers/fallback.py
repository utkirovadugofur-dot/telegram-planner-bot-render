from aiogram import Router
from aiogram.types import CallbackQuery, Message

router = Router()


@router.callback_query()
async def outdated(callback: CallbackQuery) -> None:
    await callback.answer("Эта кнопка устарела. Открой /list или /start.", show_alert=True)


@router.message()
async def fallback(message: Message) -> None:
    await message.answer("Пришли текст задачи. Список команд доступен по /help.")
