from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from app.db.models import TaskPriority
from app.keyboards.calendar import calendar_kb
from app.keyboards.main_menu import main_menu_kb, post_create_kb
from app.keyboards.task_keyboards import (
    category_kb,
    deadline_date_kb,
    deadline_time_kb,
    duration_kb,
    priority_kb,
    reminder_kb,
    task_actions_kb,
)
from app.services.scheduler_service import run_interaction_checks
from app.services.task_service import TaskService
from app.states import COMPLETE_COMMENT, CREATE_DURATION_MANUAL, CREATE_TITLE, POSTPONE_REASON
from app.utils.constants import CATEGORIES, DURATIONS, PRIORITIES
from app.utils.datetime_utils import combine_deadline, format_dt, human_dt, relative_deadline, reminder_time
from app.utils.formatting import h, minutes_label, parse_minutes


router = Router()


@router.message(Command("add"))
async def add_cmd(message: Message, command: CommandObject) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(message.from_user)
        await run_interaction_checks(service.session, message.bot, user.telegram_id)
        title = (command.args or "").strip()
        if title:
            service.set_state(user, "create_category", {"title": title})
            await message.answer("🧩 Выбери категорию:", reply_markup=category_kb())
        else:
            await ask_title(message, service, user)
    finally:
        service.close()


@router.callback_query(lambda c: c.data == "menu:create")
async def create_plan(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        await ask_title(callback.message, service, user)
        await callback.answer()
    finally:
        service.close()


async def ask_title(message: Message, service: TaskService, user) -> None:
    service.set_state(user, CREATE_TITLE, {})
    await message.answer("📌 Напиши задачу\n\nПример:\nИзучить статистику 25-50 стр")


@router.callback_query(lambda c: c.data.startswith("create:category:"))
async def choose_category(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        state = service.get_state(user)
        payload = state[1] if state else {}
        payload["category"] = callback.data.rsplit(":", 1)[1]
        service.set_state(user, "create_priority", payload)
        await callback.message.answer("🔥 Выбери приоритет:", reply_markup=priority_kb())
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data.startswith("create:priority:"))
async def choose_priority(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        state = service.get_state(user)
        payload = state[1] if state else {}
        payload["priority"] = callback.data.rsplit(":", 1)[1]
        service.set_state(user, "create_duration", payload)
        await callback.message.answer("⏳ Сколько времени нужно на выполнение?", reply_markup=duration_kb())
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data.startswith("create:duration:"))
async def choose_duration(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        state = service.get_state(user)
        payload = state[1] if state else {}
        key = callback.data.rsplit(":", 1)[1]
        if key == "manual":
            service.set_state(user, CREATE_DURATION_MANUAL, payload)
            await callback.message.answer("Напиши длительность вручную. Например: 1 час 30 мин")
            await callback.answer()
            return
        payload["estimated_minutes"] = DURATIONS[key][1]
        service.set_state(user, "create_deadline", payload)
        await callback.message.answer("📅 Выбери дедлайн:", reply_markup=deadline_date_kb("create"))
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data.startswith("create:deadline:"))
async def choose_deadline(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        state = service.get_state(user)
        payload = state[1] if state else {}
        kind = callback.data.rsplit(":", 1)[1]
        if kind == "none":
            payload["deadline_at"] = None
            service.set_state(user, "create_reminder", payload)
            await callback.message.answer("🔔 Когда напомнить?", reply_markup=reminder_kb("create"))
        elif kind == "calendar":
            await callback.message.answer("📅 Выбери дату:", reply_markup=calendar_kb(prefix="create"))
        else:
            selected = relative_deadline(kind).isoformat()
            payload["deadline_date"] = selected
            service.set_state(user, "create_time", payload)
            await callback.message.answer("⏰ Выбери время:", reply_markup=deadline_time_kb(selected, "create"))
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data.startswith("create:cal:"))
async def change_calendar(callback: CallbackQuery) -> None:
    _, _, year, month = callback.data.split(":", 3)
    await callback.message.edit_reply_markup(reply_markup=calendar_kb(int(year), int(month), "create"))
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("create:day:"))
async def choose_calendar_day(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        state = service.get_state(user)
        payload = state[1] if state else {}
        selected = callback.data.rsplit(":", 1)[1]
        payload["deadline_date"] = selected
        service.set_state(user, "create_time", payload)
        await callback.message.answer("⏰ Выбери время:", reply_markup=deadline_time_kb(selected, "create"))
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data.startswith("create:time:"))
async def choose_time(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        state = service.get_state(user)
        payload = state[1] if state else {}
        _, _, raw_date, raw_time = callback.data.split(":", 3)
        payload["deadline_at"] = combine_deadline(raw_date, None if raw_time == "none" else raw_time)
        service.set_state(user, "create_reminder", payload)
        await callback.message.answer("🔔 Когда напомнить?", reply_markup=reminder_kb("create"))
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data.startswith("create:reminder:"))
async def choose_reminder(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        state = service.get_state(user)
        payload = state[1] if state else {}
        option = callback.data.rsplit(":", 1)[1]
        payload["reminder_at"] = reminder_time(payload.get("deadline_at"), option)
        task = service.create_task(user, payload)
        service.clear_state(user)
        await callback.message.answer(
            "✅ План создан\n\n"
            f"📌 Задача: {h(task.title)}\n"
            f"🧩 Категория: {CATEGORIES.get(task.category, task.category)}\n"
            f"🔥 Приоритет: {task.priority.value}\n"
            f"⏳ Время на выполнение: {minutes_label(task.estimated_minutes)}\n"
            f"📅 Дедлайн: {format_dt(task.deadline_at)}\n"
            f"🔔 Напоминание: {format_dt(task.reminder_at)}",
            reply_markup=post_create_kb(),
        )
        await callback.answer()
    finally:
        service.close()


@router.message(Command("list"))
async def list_cmd(message: Message) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(message.from_user)
        await run_interaction_checks(service.session, message.bot, user.telegram_id)
        await send_active_tasks(message, service, user)
    finally:
        service.close()


@router.callback_query(lambda c: c.data == "menu:active")
async def active_tasks(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        await run_interaction_checks(service.session, callback.bot, user.telegram_id)
        await send_active_tasks(callback.message, service, user)
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data == "menu:deadlines")
async def deadlines(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        tasks = service.upcoming_tasks(user)
        if not tasks:
            await callback.message.answer("⏰ Ближайших дедлайнов нет.", reply_markup=main_menu_kb())
        else:
            lines = ["⏰ Ближайшие дедлайны", ""]
            lines.extend(f"{i}. {h(task.title)} — {human_dt(task.deadline_at)}" for i, task in enumerate(tasks, 1))
            await callback.message.answer("\n".join(lines), reply_markup=main_menu_kb())
        await callback.answer()
    finally:
        service.close()


@router.message(Command("clear"))
async def clear_cmd(message: Message) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(message.from_user)
        count = service.clear_user_tasks(user)
        service.clear_state(user)
        await message.answer(f"Очищено задач: {count}", reply_markup=main_menu_kb())
    finally:
        service.close()


@router.message(Command("done"))
async def done_cmd(message: Message, command: CommandObject) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(message.from_user)
        raw_id = (command.args or "").strip()
        if not raw_id.isdigit():
            await message.answer("Напиши так: /done 1")
            return
        await ask_complete_comment(message, service, user, int(raw_id))
    finally:
        service.close()


async def send_active_tasks(message: Message, service: TaskService, user) -> None:
    tasks = service.active_tasks(user)
    if not tasks:
        await message.answer("📋 Активных задач нет.", reply_markup=main_menu_kb())
        return
    await message.answer("📋 Активные задачи")
    for index, task in enumerate(tasks, 1):
        await message.answer(
            f"{index}. 📌 {h(task.title)}\n"
            f"   🧩 Категория: {CATEGORIES.get(task.category, task.category)}\n"
            f"   🔥 Приоритет: {task.priority.value}\n"
            f"   ⏳ Время: {minutes_label(task.estimated_minutes)}\n"
            f"   📅 Дедлайн: {human_dt(task.deadline_at)}\n"
            f"   🔔 Напоминание: {format_dt(task.reminder_at)}",
            reply_markup=task_actions_kb(task.id),
        )


async def ask_complete_comment(message: Message, service: TaskService, user, task_id: int) -> None:
    task = service.get_task_for_user(user, task_id)
    if not task:
        await message.answer("Задача не найдена.", reply_markup=main_menu_kb())
        return
    service.set_state(user, COMPLETE_COMMENT, {"task_id": task.id})
    await message.answer(
        "📝 Напиши короткий комментарий по выполнению\n\n"
        "Пример:\nСделал полностью\nСделал частично\nБыли проблемы с данными"
    )


@router.message(F.text & ~F.text.startswith("/"))
async def task_flow_text(message: Message) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(message.from_user)
        state = service.get_state(user)
        if not state:
            await message.answer(
                "Я пока не понял действие.\n\n"
                "Выбери кнопку ниже или используй:\n"
                "/add — создать план\n"
                "/list — активные задачи\n"
                "/report — отчёт",
                reply_markup=main_menu_kb(),
            )
            return
        state_name, payload = state
        text = (message.text or "").strip()
        if state_name == CREATE_TITLE:
            if not text:
                await message.answer("Задача не может быть пустой.")
                return
            payload["title"] = text
            service.set_state(user, "create_category", payload)
            await message.answer("🧩 Выбери категорию:", reply_markup=category_kb())
        elif state_name == CREATE_DURATION_MANUAL:
            minutes = parse_minutes(text)
            if not minutes:
                await message.answer("Не понял время. Пример: 1 час 30 мин")
                return
            payload["estimated_minutes"] = minutes
            service.set_state(user, "create_deadline", payload)
            await message.answer("📅 Выбери дедлайн:", reply_markup=deadline_date_kb("create"))
        elif state_name == COMPLETE_COMMENT:
            task = service.get_task_for_user(user, int(payload["task_id"]))
            if task:
                service.complete_task(task, text or "Без комментария")
                await message.answer(
                    f"✅ Задача выполнена\n\n📌 {h(task.title)}\n📝 Комментарий: {h(text or 'Без комментария')}",
                    reply_markup=main_menu_kb(),
                )
            service.clear_state(user)
        elif state_name == POSTPONE_REASON:
            payload["reason"] = text or "Без причины"
            service.set_state(user, "postpone_deadline", payload)
            await message.answer("📅 Выбери новый дедлайн:", reply_markup=deadline_date_kb("postpone"))
        else:
            await message.answer("Сценарий устарел. Начни заново через /start.", reply_markup=main_menu_kb())
            service.clear_state(user)
    finally:
        service.close()
