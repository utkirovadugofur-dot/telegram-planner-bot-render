from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from app.config import get_settings
from app.db.models import User
from app.keyboards.main_menu import main_menu_kb, settings_kb
from app.services.task_service import TaskService
from app.utils.datetime_utils import now_local
from app.utils.formatting import h
from app.utils.telegram import render_window

router = Router()
MAIN_TEXT = "<b>DayPlan</b>\n\nНапиши задачу или выбери действие."
HELP_TEXT = (
    "<b>DayPlan · Помощь</b>\n\n"
    "Напиши задачу, например «Отправить отчёт». Выбери срок или сохрани без срока. "
    "В списке нажми на название, чтобы изменить задачу, перенести её или отметить выполненной.\n\n"
    "/add — добавить задачу\n/list — все открытые задачи\n"
    "/done 12 — завершить задачу №12\n/report — продуктивность\n"
    "/clear — отменить открытые задачи после подтверждения\n"
    "/start — выйти из текущего ввода и открыть меню"
)


@router.message(Command("start", "help", "cancel"))
@router.callback_query(F.data.in_({"menu:home", "menu:help"}))
async def show_home(event: Message | CallbackQuery, planner: TaskService, owner: User) -> None:
    callback = isinstance(event, CallbackQuery)
    show_help = event.data == "menu:help" if callback else event.text.split("@")[0].split()[0] == "/help"
    if show_help:
        text = HELP_TEXT
    else:
        total, today, late = planner.agenda_counts(owner)
        text = f"<b>DayPlan · {now_local():%d.%m}</b>\n\n"
        if total:
            text += f"До конца дня · {today}\nПросрочено · {late}\nВсего открыто · {total}\n\n"
        else:
            text += "Открытых задач пока нет.\n\n"
        text += "Напиши задачу прямо в чат или выбери действие."
    await render_window(event, planner, owner, text, main_menu_kb(), force_new=not callback)
    if callback:
        await event.answer()


@router.callback_query(F.data.in_({"menu:settings", "settings:hourly:0", "settings:hourly:1"}))
async def settings(callback: CallbackQuery, planner: TaskService, owner: User) -> None:
    if callback.data.startswith("settings:hourly:"):
        owner.hourly_prompts = callback.data.endswith(":1")
        planner.session.commit()
    status = "включены" if owner.hourly_prompts else "выключены"
    await render_window(
        callback,
        planner,
        owner,
        f"<b>Настройки</b>\n\nЧасовой пояс · {h(get_settings().timezone)}\n"
        "Время напоминания можно выбрать для каждой задачи. В момент истечения срока придёт отдельное сообщение.\n\n"
        f"Опросы о новых планах {status}. Если включить их, бот будет спрашивать о планах "
        "раз в час с 08:00 до 22:00, кроме времени ввода задачи.",
        settings_kb(owner.hourly_prompts),
    )
    await callback.answer()
