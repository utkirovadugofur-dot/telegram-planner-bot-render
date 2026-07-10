# Telegram Planner Bot Render

Serious Russian-language personal discipline planner bot for Telegram. The app runs on Render Web Service with FastAPI, aiogram 3.x, webhook mode, SQLAlchemy storage, reminders, reports, and PNG charts.

Repository: `telegram-planner-bot-render`

## Features

- One-window style main menu with inline buttons
- Guided plan creation flow
- Category, priority, duration, deadline, time, and reminder selection
- Active task list with task actions
- Completion flow with comment
- Postpone flow with reason and new deadline
- Cancel flow with confirmation
- Due reminder checks
- Overdue task checks
- Hourly planning check via protected cron endpoint
- Text reports for today, week, and month
- PNG charts generated with matplotlib
- PostgreSQL via `DATABASE_URL`
- SQLite fallback for local development
- Render-compatible webhook deployment

## Commands

```text
/start  - главное меню
/help   - помощь
/add    - создать план
/list   - активные задачи
/done   - отметить задачу выполненной
/report - отчёт
/clear  - очистить задачи
```

Most user actions are available through buttons.

## Environment Variables

| Name | Required | Description |
| --- | --- | --- |
| `BOT_TOKEN` | yes | Telegram bot token from BotFather |
| `WEBHOOK_BASE_URL` | yes | Render public URL, for example `https://telegram-planner-bot-render.onrender.com` |
| `WEBHOOK_SECRET` | yes | Random secret for Telegram webhook and cron endpoint |
| `DATABASE_URL` | production | PostgreSQL URL. If missing, app uses `sqlite:///./data/dev.db` |

Never commit real secrets. Do not put `.env` into Git.

## Database

The app uses SQLAlchemy.

- Production: PostgreSQL through `DATABASE_URL`
- Local development fallback: SQLite at `data/dev.db`

Render Free local filesystem is not persistent. SQLite is only for local testing. Production usage requires PostgreSQL or another persistent external database.

## Render Deployment

Build Command:

```bash
pip install -r requirements.txt
```

Start Command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Render automatically provides `PORT`.

On startup the app creates database tables and sets Telegram webhook to:

```text
WEBHOOK_BASE_URL + "/webhook"
```

## Health Check

```bash
curl https://telegram-planner-bot-render.onrender.com/health
```

Expected response:

```json
{"status":"healthy"}
```

Root endpoint:

```json
{"status":"ok","service":"telegram-planner-bot"}
```

## Cron Endpoint

Render Free can sleep, so the bot does not rely only on an infinite background loop. Configure an external cron service to call:

```text
GET /cron/hourly-check?secret=WEBHOOK_SECRET
```

Response:

```json
{
  "status": "ok",
  "checked_tasks": 0,
  "sent_reminders": 0,
  "sent_plan_checks": 0,
  "overdue_tasks": 0
}
```

The cron endpoint is protected by `WEBHOOK_SECRET`.

## Local Development

Create `.env` from `.env.example`:

```bash
BOT_TOKEN=your-token
WEBHOOK_BASE_URL=https://your-public-url.example.com
WEBHOOK_SECRET=random-secret
DATABASE_URL=sqlite:///./data/dev.db
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

For Telegram webhook testing locally, expose the server with HTTPS using Cloudflare Tunnel or ngrok and set `WEBHOOK_BASE_URL` to that public URL.

## Testing Checklist

- `/start` shows main menu
- `/help` explains commands
- `/add` starts full guided plan creation
- `/list` shows active tasks
- `/done 1` asks for completion comment
- `/report` shows text report
- Chart buttons send PNG charts when enough data exists
- `/clear` clears user tasks
- `/health` returns healthy JSON
- `/cron/hourly-check?secret=...` returns cron summary

## Notes

- Webhook mode only. No polling.
- No real tokens are stored in code.
- Matplotlib charts are generated as temporary PNG files and removed after sending.
- PostgreSQL is recommended for production.

## Cloudflare Workers Version

A separate Cloudflare Workers implementation lives in `cloudflare-worker/`.
It uses TypeScript, Telegram webhook mode, Cloudflare D1, and Cron Triggers.
The Render/FastAPI version in `app/` remains unchanged.

See `cloudflare-worker/README.md` for deployment steps.
