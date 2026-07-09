from aiogram import Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from app.keyboards.main_menu import main_menu_kb, settings_kb
from app.services.scheduler_service import run_interaction_checks
from app.services.task_service import TaskService


router = Router()

MAIN_TEXT = (
    "👋 Personal Discipline Planner Bot\n\n"
    "Я помогаю планировать задачи, напоминаю о дедлайнах, каждый час спрашиваю новые планы, "
    "проверяю выполнение и в конце дня показываю отчёт с диаграммой.\n\n"
    "Выбери действие:"
)

HELP_TEXT = (
    "Команды:\n"
    "/start — главное меню\n"
    "/add — создать план\n"
    "/list — активные задачи\n"
    "/done — отметить задачу выполненной\n"
    "/report — отчёт\n"
    "/clear — очистить задачи\n\n"
    "Основной сценарий работает через кнопки: создай план, выбери категорию, приоритет, время, дедлайн и напоминание."
)


async def send_main_menu(target) -> None:
    await target.answer(MAIN_TEXT, reply_markup=main_menu_kb())


@router.message(Command("start"))
async def start_cmd(message: Message) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(message.from_user)
        await run_interaction_checks(service.session, message.bot, user.telegram_id)
        await send_main_menu(message)
    finally:
        service.close()


@router.message(Command("help"))
async def help_cmd(message: Message) -> None:
    await message.answer(HELP_TEXT, reply_markup=main_menu_kb())


@router.callback_query(lambda c: c.data == "menu:home")
async def home_callback(callback: CallbackQuery) -> None:
    await send_main_menu(callback.message)
    await callback.answer()


@router.callback_query(lambda c: c.data == "menu:settings")
async def settings_callback(callback: CallbackQuery) -> None:
    await callback.message.answer(
        "⚙️ Настройки\n\nТекущий часовой пояс: Asia/Tashkent",
        reply_markup=settings_kb(),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data in {"settings:timezone", "settings:reminders"})
async def settings_info(callback: CallbackQuery) -> None:
    await callback.message.answer(
        "Пока настройки фиксированные.\n"
        "Часовой пояс: Asia/Tashkent\n"
        "Напоминания задаются отдельно для каждого плана.",
        reply_markup=settings_kb(),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "hourly:ok")
async def hourly_ok(callback: CallbackQuery) -> None:
    await callback.message.answer("Отлично. Держим планы под контролем.", reply_markup=main_menu_kb())
    await callback.answer()
