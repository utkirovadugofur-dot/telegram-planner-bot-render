import os
from contextlib import asynccontextmanager
from secrets import compare_digest

from aiogram.types import Update
from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.bot import create_bot, create_dispatcher
from app.config import get_settings
from app.db.database import get_session
from app.db.migrations import run_migrations
from app.services.scheduler_service import run_hourly_check, run_reminders

settings = get_settings()
bot = None
dispatcher = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global bot, dispatcher

    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN environment variable is required.")
    if settings.register_webhook and not settings.webhook_base_url:
        raise RuntimeError("WEBHOOK_BASE_URL environment variable is required.")
    if not settings.webhook_secret:
        raise RuntimeError("WEBHOOK_SECRET environment variable is required.")

    if os.getenv("RENDER") and settings.database_url.startswith("sqlite"):
        raise RuntimeError("Configure persistent DATABASE_URL before running DayPlan on Render.")
    if not settings.cron_secret or settings.cron_secret == settings.webhook_secret:
        raise RuntimeError("Set a separate CRON_SECRET for the reminder scheduler.")

    run_migrations()
    bot = create_bot(settings.bot_token)
    dispatcher = create_dispatcher()

    try:
        # Starting a preview must never silently redirect an existing bot.
        if settings.register_webhook:
            await bot.set_webhook(
                url=settings.webhook_url,
                secret_token=settings.webhook_secret,
                drop_pending_updates=False,
            )
        yield
    finally:
        await bot.session.close()
        bot = dispatcher = None


app = FastAPI(title="Telegram Planner Bot", lifespan=lifespan)


@app.get("/")
async def root() -> dict[str, str]:
    return {"status": "ok", "service": "telegram-planner-bot"}


@app.get("/health")
def health() -> JSONResponse:
    try:
        with get_session() as session:
            session.execute(text("SELECT 1 FROM reminder_deliveries LIMIT 1"))
    except SQLAlchemyError:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return JSONResponse({"status": "healthy"})


@app.post("/cron/reminders")
@app.post("/cron/hourly-check")
async def scheduled_check(request: Request, x_cron_secret: str = Header(default="")) -> JSONResponse:
    if not settings.cron_secret or not compare_digest(x_cron_secret.encode(), settings.cron_secret.encode()):
        return JSONResponse({"status": "error", "detail": "forbidden"}, status_code=403)
    if bot is None:
        return JSONResponse({"status": "error", "detail": "bot is not ready"}, status_code=503)

    session = get_session()
    try:
        check = run_hourly_check if request.url.path.endswith("/hourly-check") else run_reminders
        result = await check(session, bot)
        return JSONResponse({"status": "ok", **result})
    finally:
        session.close()


@app.post("/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> JSONResponse:
    if not settings.webhook_secret or not compare_digest(
        (x_telegram_bot_api_secret_token or "").encode(), settings.webhook_secret.encode()
    ):
        return JSONResponse({"ok": False, "error": "invalid webhook secret"}, status_code=403)

    try:
        payload = await request.json()
        if bot is None or dispatcher is None:
            return JSONResponse({"ok": False, "error": "bot is not ready"}, status_code=503)
        update = Update.model_validate(payload, context={"bot": bot})
    except ValueError:
        return JSONResponse({"ok": False, "error": "invalid update"}, status_code=400)

    await dispatcher.feed_update(bot, update)
    return JSONResponse({"ok": True})
