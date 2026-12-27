from aiogram import F, Router
from aiogram.types import CallbackQuery

from app.db.models import Task, TaskStatus, User
from app.handlers.tasks import show_dates
from app.keyboards.main_menu import button, home_row, keyboard
from app.keyboards.task_keyboards import cancel_confirm_kb, task_actions_kb
from app.services.task_service import OPEN, TaskService
from app.states import COMPLETE_COMMENT
from app.utils.constants import CATEGORIES, PRIORITIES
from app.utils.datetime_utils import format_dt, now_local, to_local
from app.utils.formatting import h, minutes_label, notice_body
from app.utils.telegram import render_window, render_window_to_user

router = Router()


def task_card(task: Task, back: str):
    due = to_local(task.deadline_at)
    status = {
        TaskStatus.completed: "Выполнено",
        TaskStatus.cancelled: "Отменено",
        TaskStatus.missed: "Просрочено",
    }.get(task.status, "Просрочено" if due and due <= now_local() else "В работе")
    lines = [
        f"<b>№{task.id} · {status}</b>",
        "",
        h(task.title),
        "",
        f"Срок · {format_dt(due)}",
        f"Приоритет · {PRIORITIES[task.priority.value]}",
        f"Категория · {CATEGORIES.get(task.category, 'Другое')}",
    ]
    if task.status in OPEN:
        lines.append(f"Напоминание · {format_dt(task.reminder_at)}")
        markup = task_actions_kb(task.id, back, scheduled=bool(due))
    else:
        if task.completed_at:
            lines.append(f"Выполнено · {format_dt(task.completed_at)}")
        if task.completion_comment:
            lines.append(f"Комментарий · {h(task.completion_comment[:800])}")
        markup = keyboard([button("К списку", back)], home_row())
    if task.estimated_minutes:
        lines.append(f"Длительность · {minutes_label(task.estimated_minutes)}")
    if task.postponed_count:
        lines.append(f"Переносов · {task.postponed_count}")
    return "\n".join(lines), markup


@router.callback_query(F.data.regexp(r"^open:[0-9]{1,10}:(all|today|late|later|inbox|history):[0-9]{1,7}$"))
async def open_task(callback: CallbackQuery, planner: TaskService, owner: User) -> None:
    _, raw_id, scope, page = callback.data.split(":")
    task = planner.get_task_for_user(owner, int(raw_id))
    if not task:
        await callback.answer("Задача не найдена.", show_alert=True)
        return
    planner.clear_state(owner)
    text, markup = task_card(task, f"list:{scope}:{page}")
    await render_window(callback, planner, owner, text, markup)
    await callback.answer()


@router.callback_query(F.data.regexp(r"^notice:(open|finish):[0-9]{1,10}$"))
async def from_notification(callback: CallbackQuery, planner: TaskService, owner: User) -> None:
    # A reminder is a separate Telegram message. It must not invalidate the active draft.
    _, action, raw_id = callback.data.split(":")
    task = planner.get_task_for_user(owner, int(raw_id))
    if not task or task.status not in OPEN:
        await callback.answer("Задача уже закрыта или недоступна.", show_alert=True)
        return
    if action == "finish":
        visible = (callback.message.text or "").partition("\n\n")[2]
        if visible != notice_body(task.title, task.deadline_at):
            await callback.answer("Задача изменилась. Открой её и проверь новый срок.", show_alert=True)
            return
        planner.complete_task(task)
        await callback.answer("Задача выполнена.")
        await callback.message.edit_text(f"✓ Выполнено · {h(task.title)}")
        return
    state = planner.get_state(owner)
    planner.session.commit()
    if state and state[0] != "idle":
        await callback.answer("Заверши текущий ввод или выйди через /cancel.", show_alert=True)
        return
    text, markup = task_card(task, "list:all:0")
    await render_window_to_user(callback.bot, planner, owner, text, markup)
    await callback.answer("Задача открыта в меню.")


@router.callback_query(
    F.data.regexp(
        r"^task:(finish|comment|edit|postpone|cancel|cancel_yes):[0-9]{1,10}"
        r"(?::(?:all|today|late|later|inbox|history):[0-9]{1,7})?$"
    )
)
async def task_action(callback: CallbackQuery, planner: TaskService, owner: User) -> None:
    _, action, raw_id, *context = callback.data.split(":", 3)
    back = context[0] if context else "all:0"
    task = planner.get_task_for_user(owner, int(raw_id))
    if not task or task.status not in OPEN:
        await callback.answer("Задача уже закрыта или недоступна.", show_alert=True)
        return
    payload = {"task_id": task.id, "title": task.title, "back": f"list:{back}"}
    if action == "postpone":
        await show_dates(callback, planner, owner, "postpone", payload)
    elif action in {"edit", "comment"}:
        rename = action == "edit"
        planner.set_state(owner, "rename" if rename else COMPLETE_COMMENT, payload)
        prompt = (
            "Напиши новое название."
            if rename
            else "Что удалось сделать? Отправь комментарий, чтобы завершить задачу."
        )
        await render_window(
            callback,
            planner,
            owner,
            f"<b>{h(task.title)}</b>\n\n{prompt}",
            keyboard([button("К задаче", f"open:{task.id}:{back}")]),
        )
    elif action == "cancel":
        planner.set_state(owner, "confirm_cancel", payload)
        await render_window(
            callback,
            planner,
            owner,
            f"Отменить задачу «{h(task.title)}»? Она останется в истории.",
            cancel_confirm_kb(task.id, back),
        )
    else:
        if action == "cancel_yes":
            state, draft = planner.get_state(owner) or ("", {})
            if state != "confirm_cancel" or draft.get("task_id") != task.id:
                await callback.answer("Сначала выбери задачу для отмены.", show_alert=True)
                return
            planner.cancel_task(task)
            back = draft.get("back", "list:all:0").removeprefix("list:")
            heading = "Задача отменена"
        else:
            planner.complete_task(task)
            heading = "✓ Выполнено"
        planner.clear_state(owner)
        await render_window(
            callback,
            planner,
            owner,
            f"<b>{heading}</b>\n\n{h(task.title)}",
            keyboard([button("К списку", f"list:{back}")], home_row()),
        )
    await callback.answer()


@router.callback_query(F.data == "ignore")
async def ignore(callback: CallbackQuery) -> None:
    await callback.answer()
