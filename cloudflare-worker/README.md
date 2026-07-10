# Cloudflare Workers Planner Bot

Отдельная Cloudflare Workers версия Telegram planner bot. Python/FastAPI Render-версия в корне репозитория не используется и не меняется.

## Stack

- TypeScript
- Cloudflare Workers
- Cloudflare D1
- Cloudflare Cron Triggers
- Telegram Bot API over `fetch`
- Webhook mode only

## Endpoints

- `GET /` -> `{"status":"ok","service":"plannerfor-oktam-cloudflare-worker"}`
- `GET /health` -> `{"status":"healthy"}`
- `POST /webhook` -> Telegram webhook, requires `X-Telegram-Bot-Api-Secret-Token`
- `GET /set-webhook?secret=WEBHOOK_SECRET` -> registers `https://WORKER_URL/webhook`

## Deploy

1. Install dependencies:

```bash
npm install
```

2. Login:

```bash
npx wrangler login
```

3. Create D1:

```bash
npx wrangler d1 create plannerfor_oktam_db
```

4. Update `wrangler.toml` `database_id` with the created D1 id.

5. Apply schema:

```bash
npx wrangler d1 execute plannerfor_oktam_db --file=./schema.sql --remote
```

6. Set secrets:

```bash
npx wrangler secret put BOT_TOKEN
npx wrangler secret put WEBHOOK_SECRET
```

7. Deploy:

```bash
npx wrangler deploy
```

8. Set webhook:

```text
https://YOUR_WORKER_URL/set-webhook?secret=WEBHOOK_SECRET
```

9. Test in Telegram:

```text
/start
```

## Checks

```bash
npm run typecheck
npm test
```

## Notes

- Do not commit real secrets.
- Cron runs every 10 minutes, but hourly planning prompts are sent once per user per Asia/Tashkent hour from 08:00 to 22:00.
- Reports and charts are text/emoji messages because Workers do not use matplotlib.
