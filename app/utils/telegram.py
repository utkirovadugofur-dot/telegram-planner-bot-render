from __future__ import annotations

from dataclasses import dataclass

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, Message


IGNORED_TELEGRAM_ERRORS = (
    "message is not modified",
    "message to edit not found",
    "message can't be edited",
    "query is too old",
    "message identifier is not specified",
    "message to delete not found",
)


@dataclass
class WindowResult:
    message: Message | None = None
    stale: bool = False


def _is_ignored_error(error: TelegramBadRequest) -> bool:
    text = str(error).lower()
    return any(fragment in text for fragment in IGNORED_TELEGRAM_ERRORS)


def _is_callback_like(value) -> bool:
    return isinstance(value, CallbackQuery) or (hasattr(value, "message") and hasattr(value, "from_user"))


async def _safe_callback_answer(callback: CallbackQuery, text: str | None = None, show_alert: bool = False) -> None:
    try:
        await callback.answer(text, show_alert=show_alert)
    except TelegramBadRequest as exc:
        if not _is_ignored_error(exc):
            raise


async def safe_edit_or_answer(message_or_callback, text: str, reply_markup=None):
    if _is_callback_like(message_or_callback):
        try:
            if message_or_callback.message:
                return await message_or_callback.message.edit_text(text, reply_markup=reply_markup)
        except TelegramBadRequest as exc:
            if "message is not modified" in str(exc).lower():
                return message_or_callback.message
            if not _is_ignored_error(exc):
                raise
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


async def _disable_markup(bot, chat_id: int | None, message_id: int | None) -> None:
    if not chat_id or not message_id:
        return
    try:
        await bot.edit_message_reply_markup(chat_id=chat_id, message_id=message_id, reply_markup=None)
    except TelegramBadRequest as exc:
        if not _is_ignored_error(exc):
            raise


async def _delete_message(bot, chat_id: int | None, message_id: int | None) -> None:
    if not chat_id or not message_id:
        return
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except TelegramBadRequest as exc:
        if not _is_ignored_error(exc):
            raise


async def delete_temporary_media(bot, service, user) -> None:
    if user.temporary_media_message_id and user.active_menu_chat_id:
        await _delete_message(bot, user.active_menu_chat_id, user.temporary_media_message_id)
        service.remember_temporary_media(user, None)


async def render_window(
    target: Message | CallbackQuery,
    service,
    user,
    text: str,
    reply_markup=None,
    *,
    force_new: bool = False,
    cleanup_media: bool = True,
    stale_text: str | None = None,
    stale_reply_markup=None,
) -> WindowResult:
    bot = target.bot
    is_callback = _is_callback_like(target)
    source_message = target.message if is_callback else target
    source_chat_id = source_message.chat.id if source_message else user.telegram_id
    source_message_id = source_message.message_id if source_message else None

    if is_callback:
        is_stale = (
            user.active_menu_message_id is not None
            and source_message_id is not None
            and source_message_id != user.active_menu_message_id
        )
        if is_stale:
            await _disable_markup(bot, source_chat_id, source_message_id)
            await _safe_callback_answer(target, "Это старое меню. Используй последнее окно управления.", show_alert=True)
            if stale_text is not None:
                result = await render_window_to_user(
                    bot,
                    service,
                    user,
                    stale_text,
                    reply_markup=stale_reply_markup,
                    cleanup_media=cleanup_media,
                )
                result.stale = True
                return result
            return WindowResult(stale=True)

    if cleanup_media:
        await delete_temporary_media(bot, service, user)

    if force_new and user.active_menu_chat_id and user.active_menu_message_id:
        await _disable_markup(bot, user.active_menu_chat_id, user.active_menu_message_id)
        await _delete_message(bot, user.active_menu_chat_id, user.active_menu_message_id)
        service.clear_active_menu(user)

    active_chat_id = user.active_menu_chat_id
    active_message_id = user.active_menu_message_id
    if is_callback and not active_message_id and source_message is not None and not force_new:
        try:
            edited = await source_message.edit_text(text, reply_markup=reply_markup)
            service.remember_active_menu(user, edited.chat.id, edited.message_id)
            return WindowResult(message=edited)
        except TelegramBadRequest as exc:
            if "message is not modified" in str(exc).lower():
                service.remember_active_menu(user, source_message.chat.id, source_message.message_id)
                return WindowResult(message=source_message)
            if not _is_ignored_error(exc):
                raise

    if active_chat_id and active_message_id and not force_new:
        try:
            await bot.edit_message_text(text, chat_id=active_chat_id, message_id=active_message_id, reply_markup=reply_markup)
            return WindowResult(message=None, stale=False)
        except TelegramBadRequest as exc:
            if "message is not modified" in str(exc).lower():
                try:
                    await bot.edit_message_reply_markup(chat_id=active_chat_id, message_id=active_message_id, reply_markup=reply_markup)
                except TelegramBadRequest as inner:
                    if not _is_ignored_error(inner):
                        raise
                return WindowResult(message=None, stale=False)
            if not _is_ignored_error(exc):
                raise
            await _disable_markup(bot, active_chat_id, active_message_id)
            service.clear_active_menu(user)

    message = await bot.send_message(source_chat_id, text, reply_markup=reply_markup)
    service.remember_active_menu(user, message.chat.id, message.message_id)
    return WindowResult(message=message, stale=False)


async def render_window_to_user(
    bot,
    service,
    user,
    text: str,
    reply_markup=None,
    *,
    cleanup_media: bool = True,
) -> WindowResult:
    if cleanup_media:
        await delete_temporary_media(bot, service, user)

    if user.active_menu_chat_id and user.active_menu_message_id:
        try:
            await bot.edit_message_text(
                text,
                chat_id=user.active_menu_chat_id,
                message_id=user.active_menu_message_id,
                reply_markup=reply_markup,
            )
            return WindowResult()
        except TelegramBadRequest as exc:
            if "message is not modified" in str(exc).lower():
                try:
                    await bot.edit_message_reply_markup(
                        chat_id=user.active_menu_chat_id,
                        message_id=user.active_menu_message_id,
                        reply_markup=reply_markup,
                    )
                except TelegramBadRequest as inner:
                    if not _is_ignored_error(inner):
                        raise
                return WindowResult()
            if not _is_ignored_error(exc):
                raise
            await _disable_markup(bot, user.active_menu_chat_id, user.active_menu_message_id)
            service.clear_active_menu(user)

    message = await bot.send_message(user.telegram_id, text, reply_markup=reply_markup)
    service.remember_active_menu(user, message.chat.id, message.message_id)
    return WindowResult(message=message)
