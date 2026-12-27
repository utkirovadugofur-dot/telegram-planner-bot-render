from __future__ import annotations

import asyncio
import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from app.db.models import User
from app.keyboards.report_keyboards import chart_menu_kb, report_menu_kb
from app.services.chart_service import CHART_TITLES, generate_chart
from app.services.report_service import PERIOD_LABELS, generate_text_report
from app.services.task_service import TaskService
from app.utils.telegram import render_window

router = Router()
logger = logging.getLogger(__name__)


@router.message(Command("report"))
@router.callback_query(F.data == "menu:report")
@router.callback_query(F.data.in_({f"report:{key}" for key in PERIOD_LABELS}))
async def report_period(event: Message | CallbackQuery, planner: TaskService, owner: User) -> None:
    period = "today"
    if isinstance(event, CallbackQuery) and event.data != "menu:report":
        period = event.data.split(":", 1)[1]
    text = generate_text_report(planner.session, owner.id, period)
    planner.session.commit()
    await render_window(event, planner, owner, text, report_menu_kb())
    if isinstance(event, CallbackQuery):
        await event.answer()


@router.callback_query(F.data == "menu:charts")
async def chart_menu(callback: CallbackQuery, planner: TaskService, owner: User) -> None:
    await render_window(
        callback,
        planner,
        owner,
        "<b>Диаграммы</b>\n\nДинамика за 7 дней или распределение всех задач.",
        chart_menu_kb(),
    )
    await callback.answer()


@router.callback_query(F.data.in_({f"chart:{key}" for key in CHART_TITLES}))
async def send_chart(callback: CallbackQuery, planner: TaskService, owner: User) -> None:
    chart_type = callback.data.split(":", 1)[1]
    chart = generate_chart(planner.session, owner.id, chart_type)
    # Release the read transaction before awaiting Telegram or Matplotlib.
    planner.session.commit()
    if chart:
        text = chart.summary()
    elif chart_type == "daily":
        text = "За 7 дней нет завершённых задач. Выбери другую диаграмму."
    else:
        text = "Пока нет задач. Добавь первую через /add."

    await render_window(callback, planner, owner, text, chart_menu_kb())
    await callback.answer()
    if not chart:
        return
    try:
        image = await asyncio.to_thread(chart.render_png)
        media = await callback.message.answer_photo(
            BufferedInputFile(image, filename="dayplan.png"), caption=chart.title
        )
    except (ImportError, OSError, RuntimeError, ValueError, TelegramAPIError) as exc:
        # The complete text alternative is already visible, including all values.
        logger.warning("Chart unavailable (%s)", type(exc).__name__)
        return
    planner.remember_temporary_media(owner, media.message_id)
