from __future__ import annotations

import re
from datetime import date, datetime

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message
from sqlalchemy import func, select

from app.db.models import Task, User
from app.keyboards.calendar import calendar_kb
from app.keyboards.main_menu import button, home_row, keyboard, main_menu_kb
from app.keyboards.task_keyboards import (
    SCOPES,
    category_kb,
    deadline_date_kb,
    deadline_time_kb,
    duration_kb,
    priority_kb,
    reminder_kb,
    task_actions_kb,
    task_list_actions_kb,
)
from app.services.task_service import OPEN, TaskService
from app.states import (
    COMPLETE_COMMENT,
    CREATE_DURATION_MANUAL,
    CREATE_TITLE,
    POSTPONE_REASON,
)
from app.utils.constants import CATEGORIES, DURATIONS, PRIORITIES, REMINDERS
from app.utils.datetime_utils import (
    combine_deadline,
    format_dt,
    now_local,
    relative_deadline,
    reminder_time,
)
from app.utils.formatting import h, minutes_label, parse_minutes
from app.utils.telegram import render_window

router = Router()
STALE = "Этот шаг уже завершён. Открой /list или начни заново через /add."
TIME_FORMAT = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")


async def show_dates(target, planner: TaskService, owner: User, prefix: str, draft: dict) -> None:
    planner.set_state(owner, f"{prefix}_deadline", draft)
    title = h(draft.get("title"))
    text = f"<b>{title}</b>\n\n" if title else ""
    if prefix == "create" and "category" in draft:
        text += (
            f"{CATEGORIES.get(draft['category'], 'Другое')} · {PRIORITIES.get(draft.get('priority'), 'Низкий')}"
            f" · {minutes_label(draft.get('estimated_minutes'))}\n\n"
        )
    text += "Когда закончить?" if prefix == "create" else "Выбери новый срок."
    await render_window(target, planner, owner, text, deadline_date_kb(prefix))


async def accept_title(target, planner: TaskService, owner: User, title: str) -> None:
    if not 1 <= len(title) <= 500:
        planner.set_state(owner, CREATE_TITLE)
        text = (
            "Напиши задачу, например «Отправить отчёт»." if not title else "Сократи название до 500 символов."
        )
        await render_window(target, planner, owner, text, keyboard(home_row()))
        return
    await show_dates(target, planner, owner, "create", {"title": title})


@router.message(Command("add"))
async def add_cmd(message: Message, command: CommandObject, planner: TaskService, owner: User) -> None:
    await accept_title(message, planner, owner, (command.args or "").strip())


@router.callback_query(F.data == "menu:create")
async def create_plan(callback: CallbackQuery, planner: TaskService, owner: User) -> None:
    await accept_title(callback, planner, owner, "")
    await callback.answer()


@router.callback_query(F.data.regexp(r"^create:(details|(?:category|priority|duration):[a-z0-9]+)$"))
async def details(callback: CallbackQuery, planner: TaskService, owner: User) -> None:
    _, step, *values = callback.data.split(":")
    key = values[0] if values else ""
    state, draft = planner.get_state(owner) or (None, {})
    expected = "create_deadline" if step == "details" else f"create_{step}"
    if state != expected or not draft.get("title"):
        await callback.answer(STALE, show_alert=True)
        return
    if step == "details":
        planner.set_state(owner, "create_category", draft)
        await render_window(callback, planner, owner, "Выбери категорию.", category_kb())
    elif step == "category" and key in CATEGORIES:
        planner.set_state(owner, "create_priority", {**draft, "category": key})
        await render_window(callback, planner, owner, "Какой приоритет у задачи?", priority_kb())
    elif step == "priority" and key in PRIORITIES:
        planner.set_state(owner, "create_duration", {**draft, "priority": key})
        await render_window(callback, planner, owner, "Сколько времени займёт задача?", duration_kb())
    elif step == "duration" and key == "manual":
        planner.set_state(owner, CREATE_DURATION_MANUAL, draft)
        await render_window(
            callback, planner, owner, "Напиши длительность, например «1 час 30 мин».", keyboard(home_row())
        )
    elif step == "duration" and (key in DURATIONS or key == "skip"):
        draft["estimated_minutes"] = DURATIONS[key][1] if key != "skip" else None
        await show_dates(callback, planner, owner, "create", draft)
    else:
        await callback.answer(STALE, show_alert=True)
        return
    await callback.answer()


async def select_time(target, planner, owner, prefix: str, draft: dict, raw_time: str) -> bool:
    if not TIME_FORMAT.fullmatch(raw_time):
        return False
    deadline = combine_deadline(draft["deadline_date"], raw_time)
    if deadline <= now_local():
        return False
    planner.set_state(owner, f"{prefix}_reminder", {**draft, "deadline_at": deadline})
    await render_window(
        target,
        planner,
        owner,
        f"<b>Срок · {format_dt(deadline)}</b>\n\nКогда напомнить заранее? В сам срок бот тоже напишет.",
        reminder_kb(prefix),
    )
    return True


async def save_schedule(callback, planner, owner, prefix: str, draft: dict, option: str) -> bool:
    deadline = draft.get("deadline_at")
    if deadline and deadline <= now_local():
        await callback.answer("Срок уже прошёл. Выбери другую дату.", show_alert=True)
        return False
    reminder = reminder_time(deadline, option)
    if reminder and not now_local() < reminder < deadline:
        await callback.answer(
            "Напоминание должно быть позже текущего времени и раньше срока.", show_alert=True
        )
        return False
    if prefix == "create":
        if not 1 <= len(draft.get("title", "")) <= 500:
            await callback.answer("Укажи название от 1 до 500 символов через /add.", show_alert=True)
            return False
        # Clear the confirmation and save the task/history in the same transaction.
        planner.clear_state(owner, commit=False)
        task = planner.create_task(owner, {**draft, "reminder_at": reminder})
        heading = "Задача добавлена"
    else:
        task = planner.get_task_for_user(owner, draft["task_id"])
        if not task or task.status not in OPEN:
            await callback.answer("Задача уже закрыта или недоступна.", show_alert=True)
            return False
        planner.clear_state(owner, commit=False)
        planner.postpone_task(task, draft.get("reason", ""), deadline, reminder)
        heading = "Срок изменён"
    text = f"<b>{heading} · №{task.id}</b>\n\n{h(task.title)}\n"
    text += f"Срок · {format_dt(deadline)}" if deadline else "Без срока"
    if reminder:
        text += f"\nНапомню · {format_dt(reminder)}"
    await render_window(
        callback,
        planner,
        owner,
        text,
        task_actions_kb(task.id, draft.get("back", "list:all:0"), scheduled=bool(deadline)),
    )
    return True


@router.callback_query(F.data.regexp(r"^(create|postpone):(deadline|day|cal|time|reminder|back|reason)\b"))
async def schedule(callback: CallbackQuery, planner: TaskService, owner: User) -> None:
    prefix, step, *args = callback.data.split(":", 2)
    value = args[0] if args else ""
    state, draft = planner.get_state(owner) or ("", {})
    expected = {
        "deadline": ["deadline"],
        "cal": ["deadline"],
        "day": ["deadline"],
        "reason": ["deadline"],
        "time": ["time"],
        "reminder": ["reminder"],
        "back": ["deadline", "time", "reminder"],
    }
    if state not in {f"{prefix}_{stage}" for stage in expected[step]} or not draft.get(
        "title" if prefix == "create" else "task_id"
    ):
        await callback.answer(STALE, show_alert=True)
        return
    if step == "back":
        draft.pop("deadline_at", None)
        draft.pop("deadline_date", None)
        await show_dates(callback, planner, owner, prefix, draft)
    elif step == "reason" and prefix == "postpone":
        planner.set_state(owner, POSTPONE_REASON, draft)
        await render_window(callback, planner, owner, "Напиши причину переноса.", keyboard(home_row()))
    elif step == "deadline" and value == "none" and prefix == "create":
        if not await save_schedule(callback, planner, owner, prefix, {**draft, "deadline_at": None}, "none"):
            return
    elif (step == "deadline" and value == "calendar") or step == "cal":
        if step == "cal":
            if not re.fullmatch(r"[1-9][0-9]{3}:(?:[1-9]|1[0-2])", value) or value.startswith("9999:"):
                await callback.answer("Выбери другой месяц.", show_alert=True)
                return
            year, month = map(int, value.split(":"))
            markup = calendar_kb(year, month, prefix)
        else:
            markup = calendar_kb(prefix=prefix)
        await render_window(callback, planner, owner, "Выбери дату.", markup)
    elif step == "day" or (step == "deadline" and value in {"today", "tomorrow", "week"}):
        try:
            selected = date.fromisoformat(value) if step == "day" else relative_deadline(value)
        except ValueError:
            await callback.answer("Выбери дату в календаре.", show_alert=True)
            return
        if combine_deadline(selected.isoformat(), "23:59") <= now_local():
            await callback.answer("Выбери будущую дату.", show_alert=True)
            return
        draft["deadline_date"] = selected.isoformat()
        planner.set_state(owner, f"{prefix}_time", draft)
        await render_window(
            callback,
            planner,
            owner,
            f"<b>{selected:%d.%m.%Y}</b>\n\nВыбери время или напиши его в чате, например 14:35.",
            deadline_time_kb(draft["deadline_date"], prefix),
        )
    elif step == "time" and value.partition(":")[0] == draft.get("deadline_date"):
        if not await select_time(callback, planner, owner, prefix, draft, value.partition(":")[2]):
            await callback.answer("Выбери время в будущем.", show_alert=True)
            return
    elif step == "reminder" and value in REMINDERS and isinstance(draft.get("deadline_at"), datetime):
        if not await save_schedule(callback, planner, owner, prefix, draft, value):
            return
    else:
        await callback.answer(STALE, show_alert=True)
        return
    await callback.answer()


@router.message(Command("list"))
@router.callback_query(F.data.in_({"menu:active", "menu:deadlines"}))
@router.callback_query(F.data.regexp(r"^list:(all|today|late|later|inbox|history):[0-9]{1,7}$"))
async def send_active_tasks(event: Message | CallbackQuery, planner: TaskService, owner: User) -> None:
    scope, page = "all", 0
    if isinstance(event, CallbackQuery) and event.data.startswith("list:"):
        _, scope, raw_page = event.data.split(":")
        page = int(raw_page)
    tasks, more = planner.task_page(owner, scope, page)
    text = f"<b>{SCOPES[scope]}</b>"
    if page or more:
        text += f" · стр. {page + 1}"
    if tasks:
        text += "\n\nНажми на задачу, чтобы открыть её."
    elif page:
        text += "\n\nЗадачи переместились. Вернись на предыдущую страницу."
    else:
        text += "\n\nЗдесь пока пусто. Добавь задачу или выбери другой список."
    await render_window(event, planner, owner, text, task_list_actions_kb(tasks, scope, page, more))
    if isinstance(event, CallbackQuery):
        await event.answer()


@router.message(Command("clear"))
async def clear_cmd(message: Message, planner: TaskService, owner: User) -> None:
    count, last_id = planner.session.execute(
        select(func.count(), func.max(Task.id)).where(Task.user_id == owner.id, Task.status.in_(OPEN))
    ).one()
    if not count:
        await message.answer("Нет открытых задач для отмены.")
        return
    planner.set_state(owner, "confirm_archive", {"last_id": last_id})
    await render_window(
        message,
        planner,
        owner,
        f"Отменить все открытые задачи ({count})? Напоминания прекратятся. Задачи останутся в истории.",
        keyboard(
            [button("Отменить все открытые задачи", f"archive:{last_id}")],
            [button("Оставить задачи", "menu:active")],
        ),
    )


@router.callback_query(F.data.regexp(r"^archive:[0-9]{1,10}$"))
async def archive(callback: CallbackQuery, planner: TaskService, owner: User) -> None:
    state, draft = planner.get_state(owner) or ("", {})
    last_id = int(callback.data.split(":")[1])
    if state != "confirm_archive" or draft.get("last_id") != last_id:
        await callback.answer(STALE, show_alert=True)
        return
    count = planner.archive_open(owner, last_id)
    planner.clear_state(owner)
    await render_window(
        callback, planner, owner, f"Отменено задач · {count}. История сохранена.", main_menu_kb()
    )
    await callback.answer()


@router.message(Command("done"))
async def done_cmd(message: Message, command: CommandObject, planner: TaskService, owner: User) -> None:
    raw = (command.args or "").strip()
    if not re.fullmatch("[0-9]{1,10}", raw):
        await message.answer("Укажи номер из карточки задачи, например /done 12.")
        return
    task = planner.get_task_for_user(owner, int(raw))
    if not task or task.status not in OPEN:
        await message.answer("Задача уже закрыта или недоступна. Открой /list.")
        return
    planner.complete_task(task)
    planner.clear_state(owner)
    await render_window(message, planner, owner, f"✓ Выполнено · {h(task.title)}", main_menu_kb())


@router.message(F.text & ~F.text.startswith("/"))
async def task_flow_text(message: Message, planner: TaskService, owner: User) -> None:
    state, draft = planner.get_state(owner) or ("idle", {})
    text = (message.text or "").strip()
    if state in {"idle", CREATE_TITLE}:
        await accept_title(message, planner, owner, text)
    elif state in {"create_time", "postpone_time"} and draft.get("deadline_date"):
        if not await select_time(message, planner, owner, state.split("_")[0], draft, text):
            await message.answer("Укажи время в будущем в формате ЧЧ:ММ, например 18:30.")
    elif state == CREATE_DURATION_MANUAL:
        minutes = parse_minutes(text)
        if not minutes:
            await message.answer("Напиши длительность, например «45 мин» или «1 час 30 мин».")
            return
        await show_dates(message, planner, owner, "create", {**draft, "estimated_minutes": minutes})
    elif state in {COMPLETE_COMMENT, POSTPONE_REASON, "rename"} and draft.get("task_id"):
        task = planner.get_task_for_user(owner, draft["task_id"])
        if not task or task.status not in OPEN:
            planner.clear_state(owner)
            await message.answer("Задача уже закрыта или недоступна. Открой /list.")
            return
        if not text or len(text) > 500:
            await message.answer("Напиши от 1 до 500 символов.")
            return
        if state == POSTPONE_REASON:
            await show_dates(message, planner, owner, "postpone", {**draft, "reason": text})
            return
        if state == COMPLETE_COMMENT:
            planner.complete_task(task, text)
            heading = "Выполнено"
            markup = main_menu_kb()
        else:
            planner.rename_task(task, text)
            heading = "Название изменено"
            markup = task_actions_kb(
                task.id, draft.get("back", "list:all:0"), scheduled=bool(task.deadline_at)
            )
        planner.clear_state(owner)
        await render_window(message, planner, owner, f"<b>{heading}</b>\n\n{h(task.title)}", markup)
    else:
        await message.answer("Выбери кнопку в текущем меню или используй /cancel для выхода.")
