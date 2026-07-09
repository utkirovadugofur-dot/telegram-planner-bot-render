from aiogram import Router

from app.handlers import callbacks, fallback, reports, start, tasks


router = Router()
router.include_router(start.router)
router.include_router(tasks.router)
router.include_router(reports.router)
router.include_router(callbacks.router)
router.include_router(fallback.router)
