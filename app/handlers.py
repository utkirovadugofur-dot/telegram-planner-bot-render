from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from app.keyboards import calendar_kb, cancel_confirm_kb, deadline_kb, main_menu_kb, report_kb, task_actions_kb, time_kb
from app.reports import generate_daily_report, generate_monthly_report, generate_report, generate_weekly_report
from app.scheduler import check_overdue_tasks
from app.states import ADD_WAITING_TEXT, COMPLETE_WAITING_COMMENT, POSTPONE_WAITING_REASON
from app.storage import TaskStorage, now_iso
from app.utils import h, human_deadline, iso_date, relative_deadline_date


router = Router()
storage = TaskStorage()


START_TEXT = (
    "Привет. Я бот-планировщик.\n"
    "Я помогу тебе держать задачи не в голове, а в системе.\n\n"
    "Что можно сделать:\n"
    "— добавить задачу\n"
    "— выбрать дедлайн\n"
    "— посмотреть активные задачи\n"
    "— отметить задачу как выполненную\n"
    "— перенести задачу\n"
    "— посмотреть отчёт"
)

HELP_TEXT = (
    "Команды:\n"
    "/start — главное меню\n"
    "/add — добавить задачу\n"
    "/list — активные задачи\n"
    "/done — отметить задачу выполненной\n"
    "/report — отчёт\n"
    "/clear — очистить задачи\n\n"
    "Можно не запоминать команды: почти всё доступно через кнопки."
)


@router.message(Command("start"))
async def start_command(message: Message) -> None:
    await check_overdue_tasks(storage, message.bot, message.from_user.id)
    await message.answer(START_TEXT, reply_markup=main_menu_kb())


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await check_overdue_tasks(storage, message.bot, message.from_user.id)
    await message.answer(HELP_TEXT, reply_markup=main_menu_kb())


@router.message(Command("add"))
async def add_command(message: Message, command: CommandObject) -> None:
    await check_overdue_tasks(storage, message.bot, message.from_user.id)
    task_text = (command.args or "").strip()
    if not task_text:
        await start_add_flow(message)
        return

    storage.set_state(message.from_user.id, {"state": "add_waiting_deadline", "task_text": task_text})
    await message.answer(
        "Задача сохранена временно.\nТеперь выбери дедлайн.",
        reply_markup=deadline_kb(),
    )


@router.message(Command("list"))
async def list_command(message: Message) -> None:
    await check_overdue_tasks(storage, message.bot, message.from_user.id)
    await send_active_tasks(message)


@router.message(Command("done"))
async def done_command(message: Message, command: CommandObject) -> None:
    await check_overdue_tasks(storage, message.bot, message.from_user.id)
    raw_id = (command.args or "").strip()
    if not raw_id.isdigit():
        await message.answer("Напиши так: /done 1")
        return
    await ask_completion_comment(message, int(raw_id))


@router.message(Command("report"))
async def report_command(message: Message) -> None:
    await check_overdue_tasks(storage, message.bot, message.from_user.id)
    await message.answer(generate_report(storage, message.from_user.id), reply_markup=report_kb())


@router.message(Command("clear"))
async def clear_command(message: Message) -> None:
    await check_overdue_tasks(storage, message.bot, message.from_user.id)
    deleted_count = storage.clear_user_tasks(message.from_user.id)
    storage.clear_state(message.from_user.id)
    if deleted_count == 0:
        await message.answer("Список задач уже пуст.", reply_markup=main_menu_kb())
        return
    await message.answer(f"Удалено задач: {deleted_count}.", reply_markup=main_menu_kb())


@router.callback_query(F.data == "menu:home")
async def menu_home(callback: CallbackQuery) -> None:
    await check_overdue_tasks(storage, callback.bot, callback.from_user.id)
    await callback.message.answer(START_TEXT, reply_markup=main_menu_kb())
    await callback.answer()


@router.callback_query(F.data.in_({"menu:add", "menu:quick"}))
async def menu_add(callback: CallbackQuery) -> None:
    await check_overdue_tasks(storage, callback.bot, callback.from_user.id)
    storage.set_state(callback.from_user.id, {"state": ADD_WAITING_TEXT})
    await callback.message.answer(
        "Напиши задачу, которую нужно добавить.\n\n"
        "Пример:\nСделать отчёт по звонкам"
    )
    await callback.answer()


@router.callback_query(F.data == "menu:list")
async def menu_list(callback: CallbackQuery) -> None:
    await check_overdue_tasks(storage, callback.bot, callback.from_user.id)
    await send_active_tasks(callback.message, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "menu:help")
async def menu_help(callback: CallbackQuery) -> None:
    await callback.message.answer(HELP_TEXT, reply_markup=main_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "menu:report")
async def menu_report(callback: CallbackQuery) -> None:
    await check_overdue_tasks(storage, callback.bot, callback.from_user.id)
    await callback.message.answer(generate_report(storage, callback.from_user.id), reply_markup=report_kb())
    await callback.answer()


@router.callback_query(F.data == "menu:clear")
async def menu_clear(callback: CallbackQuery) -> None:
    await check_overdue_tasks(storage, callback.bot, callback.from_user.id)
    deleted_count = storage.clear_user_tasks(callback.from_user.id)
    storage.clear_state(callback.from_user.id)
    await callback.message.answer(f"Удалено задач: {deleted_count}.", reply_markup=main_menu_kb())
    await callback.answer()


@router.callback_query(F.data.startswith("deadline:"))
async def select_deadline(callback: CallbackQuery) -> None:
    await check_overdue_tasks(storage, callback.bot, callback.from_user.id)
    kind = callback.data.split(":", 1)[1]
    state = storage.get_state(callback.from_user.id) or {}

    if kind == "none":
        await save_deadline(callback.message, callback.from_user.id, None, None)
        await callback.answer()
        return

    if kind == "calendar":
        await callback.message.answer("Выбери дату дедлайна:", reply_markup=calendar_kb())
        await callback.answer()
        return

    selected = iso_date(relative_deadline_date(kind))
    await callback.message.answer("Выбери время дедлайна:", reply_markup=time_kb(selected))
    storage.set_state(callback.from_user.id, {**state, "selected_deadline_date": selected})
    await callback.answer()


@router.callback_query(F.data.startswith("cal:"))
async def change_calendar_month(callback: CallbackQuery) -> None:
    _, year, month = callback.data.split(":", 2)
    await callback.message.edit_reply_markup(reply_markup=calendar_kb(int(year), int(month)))
    await callback.answer()


@router.callback_query(F.data.startswith("day:"))
async def select_calendar_day(callback: CallbackQuery) -> None:
    selected = callback.data.split(":", 1)[1]
    state = storage.get_state(callback.from_user.id) or {}
    storage.set_state(callback.from_user.id, {**state, "selected_deadline_date": selected})
    await callback.message.answer("Выбери время дедлайна:", reply_markup=time_kb(selected))
    await callback.answer()


@router.callback_query(F.data.startswith("time:"))
async def select_time(callback: CallbackQuery) -> None:
    _, selected_date, selected_time = callback.data.split(":", 2)
    await save_deadline(
        callback.message,
        callback.from_user.id,
        selected_date,
        None if selected_time == "none" else selected_time,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("task:done:"))
async def complete_task(callback: CallbackQuery) -> None:
    await check_overdue_tasks(storage, callback.bot, callback.from_user.id)
    task_id = int(callback.data.rsplit(":", 1)[1])
    await ask_completion_comment(callback.message, task_id, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("task:postpone:"))
async def postpone_task(callback: CallbackQuery) -> None:
    await check_overdue_tasks(storage, callback.bot, callback.from_user.id)
    task_id = int(callback.data.rsplit(":", 1)[1])
    if not storage.get_task(callback.from_user.id, task_id):
        await callback.answer("Задача не найдена.", show_alert=True)
        return
    storage.set_state(callback.from_user.id, {"state": POSTPONE_WAITING_REASON, "task_id": task_id})
    await callback.message.answer("Почему задача не была завершена?")
    await callback.answer()


@router.callback_query(F.data.startswith("task:cancel:"))
async def cancel_task(callback: CallbackQuery) -> None:
    task_id = int(callback.data.rsplit(":", 1)[1])
    await callback.message.answer("Точно отменить задачу?", reply_markup=cancel_confirm_kb(task_id))
    await callback.answer()


@router.callback_query(F.data.startswith("task:cancel_yes:"))
async def cancel_task_confirmed(callback: CallbackQuery) -> None:
    await check_overdue_tasks(storage, callback.bot, callback.from_user.id)
    task_id = int(callback.data.rsplit(":", 1)[1])
    task = storage.update_task(
        callback.from_user.id,
        task_id,
        {"status": "cancelled"},
        {"event": "cancelled"},
    )
    if not task:
        await callback.answer("Задача не найдена.", show_alert=True)
        return
    await callback.message.answer("Задача отменена.", reply_markup=main_menu_kb())
    await callback.answer()


@router.callback_query(F.data.startswith("report:"))
async def report_period(callback: CallbackQuery) -> None:
    await check_overdue_tasks(storage, callback.bot, callback.from_user.id)
    period = callback.data.split(":", 1)[1]
    generators = {
        "daily": generate_daily_report,
        "weekly": generate_weekly_report,
        "monthly": generate_monthly_report,
    }
    await callback.message.answer(generators[period](storage, callback.from_user.id), reply_markup=report_kb())
    await callback.answer()


@router.callback_query(F.data == "ignore")
async def ignore_callback(callback: CallbackQuery) -> None:
    await callback.answer()


@router.message()
async def stateful_message(message: Message) -> None:
    await check_overdue_tasks(storage, message.bot, message.from_user.id)
    state = storage.get_state(message.from_user.id)
    if not state:
        await message.answer("Я не понял сообщение. Используй кнопки или /help.", reply_markup=main_menu_kb())
        return

    current = state.get("state")
    text = (message.text or "").strip()
    if current == ADD_WAITING_TEXT:
        if not text:
            await message.answer("Задача не может быть пустой. Напиши текст задачи.")
            return
        storage.set_state(message.from_user.id, {"state": "add_waiting_deadline", "task_text": text})
        await message.answer("Выбери дедлайн:", reply_markup=deadline_kb())
        return

    if current == COMPLETE_WAITING_COMMENT:
        task_id = int(state["task_id"])
        storage.update_task(
            message.from_user.id,
            task_id,
            {
                "status": "completed",
                "completed_at": now_iso(),
                "completion_comment": text or "Без комментария",
            },
            {"event": "completed", "comment": text or "Без комментария"},
        )
        storage.clear_state(message.from_user.id)
        await message.answer("Задача выполнена.\nКомментарий сохранён.", reply_markup=main_menu_kb())
        return

    if current == POSTPONE_WAITING_REASON:
        if not text:
            await message.answer("Напиши короткую причину переноса.")
            return
        storage.set_state(
            message.from_user.id,
            {"state": "postpone_waiting_deadline", "task_id": state["task_id"], "reason": text},
        )
        await message.answer("Выбери новый дедлайн:", reply_markup=deadline_kb())
        return

    await message.answer("Состояние устарело. Начни заново через /start.", reply_markup=main_menu_kb())
    storage.clear_state(message.from_user.id)


async def start_add_flow(message: Message) -> None:
    storage.set_state(message.from_user.id, {"state": ADD_WAITING_TEXT})
    await message.answer(
        "Напиши задачу, которую нужно добавить.\n\n"
        "Пример:\nСделать отчёт по звонкам"
    )


async def save_deadline(message: Message, user_id: int, deadline_date: str | None, deadline_time: str | None) -> None:
    state = storage.get_state(user_id) or {}
    current = state.get("state")

    if current == "postpone_waiting_deadline":
        task = storage.postpone_task(user_id, int(state["task_id"]), state.get("reason", ""), deadline_date, deadline_time)
        storage.clear_state(user_id)
        if not task:
            await message.answer("Задача не найдена.", reply_markup=main_menu_kb())
            return
        await message.answer("Задача перенесена.\nПричина сохранена.", reply_markup=main_menu_kb())
        return

    task_text = state.get("task_text")
    if not task_text:
        storage.clear_state(user_id)
        await message.answer("Не нашёл текст задачи. Начни заново через /add.", reply_markup=main_menu_kb())
        return

    task = storage.create_task(user_id, task_text, deadline_date, deadline_time)
    storage.clear_state(user_id)
    await message.answer(
        f"Задача добавлена.\n\n"
        f"#{task['id']} {h(task['text'])}\n"
        f"Дедлайн: {human_deadline(task)}",
        reply_markup=main_menu_kb(),
    )


async def send_active_tasks(target, user_id: int | None = None) -> None:
    user_id = user_id or target.from_user.id
    tasks = storage.active_tasks(user_id)
    if not tasks:
        await target.answer("Список активных задач пуст.", reply_markup=main_menu_kb())
        return

    await target.answer("📋 Активные задачи:")
    for index, task in enumerate(tasks, start=1):
        await target.answer(
            f"{index}. {h(task['text'])}\n"
            f"   Дедлайн: {human_deadline(task)}\n"
            f"   Статус: {task['status']}",
            reply_markup=task_actions_kb(int(task["id"])),
        )


async def ask_completion_comment(target, task_id: int, user_id: int | None = None) -> None:
    user_id = user_id or target.from_user.id
    if not storage.get_task(user_id, task_id):
        await target.answer("Задача не найдена.", reply_markup=main_menu_kb())
        return
    storage.set_state(user_id, {"state": COMPLETE_WAITING_COMMENT, "task_id": task_id})
    await target.answer(
        "Добавь короткий комментарий по задаче.\n"
        "Например: сделал полностью / сделал частично / были проблемы с данными."
    )
