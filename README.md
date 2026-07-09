# Telegram Planner Bot for Render

A minimal Telegram task-planner bot built with FastAPI, Uvicorn, and aiogram 3.x. It runs in webhook mode and is ready to deploy as a Render Web Service.

## Features

- FastAPI web service with `GET /`, `GET /health`, and `POST /webhook`
- Telegram webhook mode only, no polling
- `/start`, `/help`, `/add`, `/list`, and `/clear` commands
- Simple JSON file storage at `data/tasks.json`
- Tasks are separated by Telegram user ID
- Environment-variable based configuration

## Create a Telegram Bot Token

1. Open Telegram and search for `@BotFather`.
2. Send `/newbot`.
3. Follow the prompts to choose a bot name and username.
4. Copy the token from BotFather.
5. Use that token as the `BOT_TOKEN` environment variable.

Never commit the real token to GitHub.

## Local Development

Create a local `.env` file based on `.env.example`:

```bash
BOT_TOKEN=your-token-from-botfather
WEBHOOK_BASE_URL=https://your-public-url.example.com
WEBHOOK_SECRET=your-random-secret
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run locally:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

For real Telegram webhook testing from your local machine, expose your local server with a tunnel such as Cloudflare Tunnel or ngrok and set `WEBHOOK_BASE_URL` to that public HTTPS URL.

## Render Deployment

1. Push this repository to GitHub.
2. In Render, create a new **Web Service**.
3. Connect the GitHub repository.
4. Use these commands:

Build Command:

```bash
pip install -r requirements.txt
```

Start Command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

5. Add the required environment variables in Render.

## Required Render Environment Variables

| Name | Example | Notes |
| --- | --- | --- |
| `BOT_TOKEN` | `123456789:abc...` | Token from BotFather |
| `WEBHOOK_BASE_URL` | `https://telegram-planner-bot-render.onrender.com` | Your Render service URL, without trailing slash |
| `WEBHOOK_SECRET` | `a-long-random-string` | Used to validate Telegram webhook requests |

Render provides `PORT` automatically. Do not set it yourself.

## Health Check

After deploy, test:

```bash
curl https://telegram-planner-bot-render.onrender.com/health
```

Expected response:

```json
{"status":"healthy"}
```

## Test the Bot in Telegram

Open your bot in Telegram and send:

```text
/start
/add Finish report tomorrow 18:00
/list
/clear
```

The app sets the Telegram webhook automatically on startup using:

```text
WEBHOOK_BASE_URL + "/webhook"
```

## Notes

- This project intentionally uses JSON file storage for simple local testing.
- Render Web Services may restart and lose local disk data unless persistent storage is configured.
- No database dependencies are included yet.
