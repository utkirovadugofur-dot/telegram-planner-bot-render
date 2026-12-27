from aiogram import BaseMiddleware, Router
from aiogram.types import CallbackQuery, Message

from app.handlers import callbacks, fallback, reports, start, tasks
from app.services.task_service import TaskService


class PlannerContext(BaseMiddleware):
    async def __call__(self, handler, event: Message | CallbackQuery, data):
        callback = isinstance(event, CallbackQuery)
        message = event.message if callback else event
        if not isinstance(message, Message) or not event.from_user or message.chat.id != event.from_user.id:
            if callback:
                await event.answer("Открой личный чат с ботом.", show_alert=True)
            return

        planner = TaskService()
        try:
            owner = planner.ensure_user(event.from_user)
            if owner.active_menu_chat_id not in (None, owner.telegram_id):
                planner.clear_active_menu(owner)
                planner.remember_temporary_media(owner, None)
            if callback:
                action = event.data or ""
                notice = action.startswith("notice:")
                if not notice and message.message_id != owner.active_menu_message_id:
                    await event.answer("Это старое меню. Открой /start.", show_alert=True)
                    return
                navigation = action.startswith(("menu:", "list:", "settings:", "report:", "chart:"))
            else:
                command = (event.text or "").partition(" ")[0].partition("@")[0]
                navigation = command in {"/start", "/cancel", "/list", "/report", "/help"}
            if navigation:
                planner.clear_state(owner)
            return await handler(event, {**data, "planner": planner, "owner": owner})
        finally:
            planner.close()


router = Router()
router.message.outer_middleware(PlannerContext())
router.callback_query.outer_middleware(PlannerContext())
router.include_router(start.router)
router.include_router(tasks.router)
router.include_router(reports.router)
router.include_router(callbacks.router)
router.include_router(fallback.router)
