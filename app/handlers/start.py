from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from app.keyboards.main_menu import main_menu_kb, settings_kb
from app.services.scheduler_service import run_interaction_checks
from app.services.task_service import TaskService
from app.utils.telegram import render_window, safe_edit_or_answer


router = Router()

MAIN_TEXT = (
    "<b>🏠 Personal Discipline Planner</b>\n\n"
    "Здесь можно создавать планы, держать дедлайны, получать напоминания и смотреть отчёты.\n"
    "Выбери действие ниже."
)

HELP_TEXT = (
    "<b>Команды</b>\n\n"
    "/start — открыть главное меню\n"
    "/add — создать план\n"
    "/list — активные задачи\n"
    "/report — отчёт\n"
    "/help — помощь"
)


async def send_main_menu(target, service: TaskService | None = None, user=None) -> None:
    if service and user:
        return await render_window(target, service, user, MAIN_TEXT, reply_markup=main_menu_kb(), force_new=isinstance(target, Message))
    return await safe_edit_or_answer(target, MAIN_TEXT, reply_markup=main_menu_kb())


@router.message(Command("start"))
async def start_cmd(message: Message) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(message.from_user)
        await run_interaction_checks(service.session, message.bot, user.telegram_id)
        await send_main_menu(message, service, user)
    finally:
        service.close()


@router.message(Command("help"))
async def help_cmd(message: Message) -> None:
    await safe_edit_or_answer(message, HELP_TEXT, reply_markup=main_menu_kb())


@router.callback_query(lambda c: c.data == "menu:home")
async def home_callback(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        result = await send_main_menu(callback, service, user)
        if not result.stale:
            await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data == "menu:settings")
async def settings_callback(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        result = await render_window(
            callback,
            service,
            user,
            "<b>⚙️ Настройки</b>\n\nТекущий часовой пояс: Asia/Tashkent",
            reply_markup=settings_kb(),
            stale_text=MAIN_TEXT,
            stale_reply_markup=main_menu_kb(),
        )
        if not result.stale:
            await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data in {"settings:timezone", "settings:reminders"})
async def settings_info(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        result = await render_window(
            callback,
            service,
            user,
            "Пока настройки фиксированные.\n"
            "Часовой пояс: Asia/Tashkent\n"
            "Напоминания задаются отдельно для каждого плана.",
            reply_markup=settings_kb(),
            stale_text=MAIN_TEXT,
            stale_reply_markup=main_menu_kb(),
        )
        if not result.stale:
            await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data == "hourly:ok")
async def hourly_ok(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        service.remember_hourly_response(user, "ok")
        result = await render_window(
            callback,
            service,
            user,
            "✅ Хорошо. Продолжай выполнять текущие задачи.",
            reply_markup=main_menu_kb(),
            stale_text=MAIN_TEXT,
            stale_reply_markup=main_menu_kb(),
        )
        if not result.stale:
            await callback.answer()
    finally:
        service.close()
