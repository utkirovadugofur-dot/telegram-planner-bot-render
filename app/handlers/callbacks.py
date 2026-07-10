from __future__ import annotations

from aiogram import Router
from aiogram.types import CallbackQuery

from app.keyboards.calendar import calendar_kb
from app.keyboards.main_menu import main_menu_kb
from app.keyboards.task_keyboards import cancel_confirm_kb, deadline_time_kb, reminder_kb
from app.services.task_service import TaskService
from app.states import COMPLETE_COMMENT, POSTPONE_REASON
from app.utils.datetime_utils import combine_deadline, format_dt, now_local, reminder_time
from app.utils.formatting import h
from app.utils.telegram import safe_edit_or_answer


router = Router()


@router.callback_query(lambda c: c.data.startswith("task:done:"))
async def done_callback(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        task_id = int(callback.data.rsplit(":", 1)[1])
        task = service.get_task_for_user(user, task_id)
        if not task:
            await callback.answer("Задача не найдена.", show_alert=True)
            return
        service.set_state(user, COMPLETE_COMMENT, {"task_id": task.id})
        await safe_edit_or_answer(
            callback,
            "<b>📝 Напиши короткий комментарий по выполнению</b>\n\n"
            "Что сделал и какой результат получил?",
        )
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data.startswith("task:postpone:"))
async def postpone_callback(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        task_id = int(callback.data.rsplit(":", 1)[1])
        task = service.get_task_for_user(user, task_id)
        if not task:
            await callback.answer("Задача не найдена.", show_alert=True)
            return
        service.set_state(user, POSTPONE_REASON, {"task_id": task.id})
        await safe_edit_or_answer(callback, "⚠️ Почему задача не завершена?")
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data.startswith("task:cancel:"))
async def cancel_callback(callback: CallbackQuery) -> None:
    task_id = int(callback.data.rsplit(":", 1)[1])
    await safe_edit_or_answer(callback, "Точно отменить задачу?", reply_markup=cancel_confirm_kb(task_id))
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("task:cancel_yes:"))
async def cancel_confirmed(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        task_id = int(callback.data.rsplit(":", 1)[1])
        task = service.get_task_for_user(user, task_id)
        if not task:
            await callback.answer("Задача не найдена.", show_alert=True)
            return
        service.cancel_task(task)
        await safe_edit_or_answer(
            callback,
            "<b>❌ Задача отменена</b>\n\n"
            "Если задача больше не нужна — нормально. Если ты просто избегаешь её, лучше перенеси и закрой позже.",
            reply_markup=main_menu_kb(),
        )
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data.startswith("task:edit:"))
async def edit_not_ready(callback: CallbackQuery) -> None:
    await callback.answer("Редактирование будет добавлено позже.", show_alert=True)


@router.callback_query(lambda c: c.data.startswith("postpone:deadline:"))
async def postpone_deadline(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        state = service.get_state(user)
        payload = state[1] if state else {}
        kind = callback.data.rsplit(":", 1)[1]
        if kind == "calendar":
            await safe_edit_or_answer(callback, "📅 Выбери дату:", reply_markup=calendar_kb(prefix="postpone"))
        else:
            from app.utils.datetime_utils import relative_deadline

            selected = relative_deadline(kind).isoformat()
            service.set_state(user, "postpone_time", {**payload, "deadline_date": selected})
            await safe_edit_or_answer(callback, "⏰ Выбери время:", reply_markup=deadline_time_kb(selected, "postpone"))
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data.startswith("postpone:cal:"))
async def postpone_calendar(callback: CallbackQuery) -> None:
    _, _, year, month = callback.data.split(":", 3)
    await callback.message.edit_reply_markup(reply_markup=calendar_kb(int(year), int(month), "postpone"))
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("postpone:day:"))
async def postpone_day(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        state = service.get_state(user)
        payload = state[1] if state else {}
        selected = callback.data.rsplit(":", 1)[1]
        service.set_state(user, "postpone_time", {**payload, "deadline_date": selected})
        await safe_edit_or_answer(callback, "⏰ Выбери время:", reply_markup=deadline_time_kb(selected, "postpone"))
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data.startswith("postpone:time:"))
async def postpone_time(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        state = service.get_state(user)
        payload = state[1] if state else {}
        _, _, raw_date, raw_time = callback.data.split(":", 3)
        deadline_at = combine_deadline(raw_date, raw_time)
        service.set_state(user, "postpone_reminder", {**payload, "deadline_at": deadline_at})
        await safe_edit_or_answer(callback, "🔔 Когда напомнить?", reply_markup=reminder_kb("postpone"))
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data.startswith("postpone:reminder:"))
async def postpone_reminder(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        state = service.get_state(user)
        payload = state[1] if state else {}
        task_id = payload.get("task_id")
        task = service.get_task_for_user(user, int(task_id)) if task_id else None
        if not task:
            await callback.answer("Задача не найдена.", show_alert=True)
            return
        option = callback.data.rsplit(":", 1)[1]
        deadline_at = payload.get("deadline_at")
        reminder_at = reminder_time(deadline_at, option)
        if reminder_at and reminder_at <= now_local():
            await callback.answer("Это напоминание уже в прошлом. Выбери другой вариант.", show_alert=True)
            return
        service.postpone_task(task, payload.get("reason", "Без причины"), deadline_at, reminder_at)
        service.clear_state(user)
        await safe_edit_or_answer(
            callback,
            "<b>🔁 Задача перенесена</b>\n\n"
            f"📌 {h(task.title)}\n"
            f"📝 Причина: {h(payload.get('reason', 'Без причины'))}\n"
            f"📅 Новый дедлайн: {format_dt(deadline_at)}",
            reply_markup=main_menu_kb(),
        )
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data == "ignore")
async def ignore(callback: CallbackQuery) -> None:
    await callback.answer()
