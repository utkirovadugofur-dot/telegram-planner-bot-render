from contextlib import asynccontextmanager

from aiogram.types import Update
from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse

from app.bot import create_bot, create_dispatcher
from app.config import get_settings
from app.db.database import get_session
from app.db.migrations import run_migrations
from app.services.scheduler_service import run_hourly_check


settings = get_settings()
bot = None
dispatcher = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global bot, dispatcher

    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN environment variable is required.")
    if not settings.webhook_base_url:
        raise RuntimeError("WEBHOOK_BASE_URL environment variable is required.")
    if not settings.webhook_secret:
        raise RuntimeError("WEBHOOK_SECRET environment variable is required.")

    run_migrations()
    bot = create_bot(settings.bot_token)
    dispatcher = create_dispatcher()

    # Telegram will include this secret in X-Telegram-Bot-Api-Secret-Token.
    await bot.set_webhook(
        url=settings.webhook_url,
        secret_token=settings.webhook_secret,
        drop_pending_updates=True,
    )
    yield
    await bot.session.close()


app = FastAPI(title="Telegram Planner Bot", lifespan=lifespan)


@app.get("/")
async def root() -> dict[str, str]:
    return {"status": "ok", "service": "telegram-planner-bot"}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "healthy"}


@app.get("/cron/hourly-check")
async def hourly_check(secret: str | None = None) -> JSONResponse:
    if secret != settings.webhook_secret:
        return JSONResponse({"status": "error", "detail": "forbidden"}, status_code=403)
    if bot is None:
        return JSONResponse({"status": "error", "detail": "bot is not ready"}, status_code=503)

    session = get_session()
    try:
        result = await run_hourly_check(session, bot)
        return JSONResponse({"status": "ok", **result})
    finally:
        session.close()


@app.post("/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> JSONResponse:
    if x_telegram_bot_api_secret_token != settings.webhook_secret:
        return JSONResponse({"ok": False, "error": "invalid webhook secret"}, status_code=403)

    try:
        payload = await request.json()
        if bot is None or dispatcher is None:
            return JSONResponse({"ok": False, "error": "bot is not ready"}, status_code=503)
        update = Update.model_validate(payload, context={"bot": bot})
    except Exception:
        return JSONResponse({"ok": False, "error": "invalid update"}, status_code=400)

    await dispatcher.feed_update(bot, update)
    return JSONResponse({"ok": True})
