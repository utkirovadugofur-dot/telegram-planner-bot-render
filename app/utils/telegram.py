from __future__ import annotations

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, Message


async def safe_edit_or_answer(message_or_callback, text: str, reply_markup=None):
    if isinstance(message_or_callback, CallbackQuery):
        try:
            if message_or_callback.message:
                return await message_or_callback.message.edit_text(text, reply_markup=reply_markup)
        except TelegramBadRequest:
            pass
        if message_or_callback.message:
            return await message_or_callback.message.answer(text, reply_markup=reply_markup)
        return await message_or_callback.bot.send_message(
            message_or_callback.from_user.id,
            text,
            reply_markup=reply_markup,
        )

    if isinstance(message_or_callback, Message):
        return await message_or_callback.answer(text, reply_markup=reply_markup)

    raise TypeError("Expected Message or CallbackQuery")
