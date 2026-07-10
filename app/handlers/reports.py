from __future__ import annotations

from pathlib import Path

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, FSInputFile, Message

from app.keyboards.main_menu import main_menu_kb
from app.keyboards.report_keyboards import chart_menu_kb, report_menu_kb
from app.services.chart_service import generate_chart
from app.services.report_service import generate_text_report
from app.services.task_service import TaskService
from app.utils.telegram import safe_edit_or_answer


router = Router()


@router.message(Command("report"))
async def report_cmd(message: Message) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(message.from_user)
        await safe_edit_or_answer(message, generate_text_report(service.session, user.id, "today"), reply_markup=report_menu_kb())
    finally:
        service.close()


@router.callback_query(lambda c: c.data == "menu:report")
async def report_menu(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        await safe_edit_or_answer(callback, generate_text_report(service.session, user.id, "today"), reply_markup=report_menu_kb())
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data.startswith("report:"))
async def report_period(callback: CallbackQuery) -> None:
    service = TaskService()
    try:
        user = service.ensure_user(callback.from_user)
        period = callback.data.split(":", 1)[1]
        await safe_edit_or_answer(callback, generate_text_report(service.session, user.id, period), reply_markup=report_menu_kb())
        await callback.answer()
    finally:
        service.close()


@router.callback_query(lambda c: c.data == "menu:charts")
async def chart_menu(callback: CallbackQuery) -> None:
    await safe_edit_or_answer(callback, "Какую диаграмму показать?", reply_markup=chart_menu_kb())
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("chart:"))
async def send_chart(callback: CallbackQuery) -> None:
    service = TaskService()
    path: Path | None = None
    try:
        user = service.ensure_user(callback.from_user)
        chart_type = callback.data.split(":", 1)[1]
        path = generate_chart(service.session, user.id, chart_type)
        if not path:
            await safe_edit_or_answer(callback, "Недостаточно данных для диаграммы.", reply_markup=chart_menu_kb())
            await callback.answer()
            return
        await callback.message.answer_photo(FSInputFile(path), caption="📈 Диаграмма", reply_markup=main_menu_kb())
        await callback.answer()
    finally:
        service.close()
        if path and path.exists():
            try:
                path.unlink()
            except OSError:
                pass
