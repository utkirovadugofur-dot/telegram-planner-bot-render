# Telegram Planner Bot for Render

Русскоязычный Telegram-бот-планировщик задач на FastAPI и aiogram 3.x. Проект рассчитан на Render Web Service и работает только в webhook mode.

## Возможности

- Главное меню с inline-кнопками
- Добавление задач через команду `/add` или кнопки
- Выбор дедлайна кнопками: сегодня, завтра, на этой неделе, календарь, без дедлайна
- Выбор времени кнопками от `08:00` до `23:00`
- Активные задачи со статусами
- Выполнение задачи с комментарием
- Перенос задачи с причиной и новым дедлайном
- Отмена задачи с подтверждением
- Отчёты за сегодня, неделю и месяц
- Проверка просроченных задач на каждом входящем взаимодействии
- Cron-ready endpoint: `GET /cron/hourly-check?secret=...`

## Команды

```text
/start  - главное меню
/help   - помощь
/add    - добавить задачу
/list   - активные задачи
/done   - отметить задачу выполненной, например /done 1
/report - отчёт
/clear  - очистить задачи
```

Пользователь может работать почти полностью через кнопки.

## Telegram BotFather

1. Открой Telegram и найди `@BotFather`.
2. Отправь `/newbot`.
3. Выбери имя и username бота.
4. Скопируй токен.
5. Добавь токен в Render как `BOT_TOKEN`.

Не добавляй реальный токен в код, README или GitHub.

## Environment Variables

| Name | Example | Description |
| --- | --- | --- |
| `BOT_TOKEN` | `123456789:abc...` | Токен от BotFather |
| `WEBHOOK_BASE_URL` | `https://telegram-planner-bot-render.onrender.com` | Публичный URL Render без `/` в конце |
| `WEBHOOK_SECRET` | `long-random-secret` | Секрет для Telegram webhook и cron endpoint |

Render сам задаёт `PORT`; вручную его добавлять не нужно.

## Render Deployment

Build Command:

```bash
pip install -r requirements.txt
```

Start Command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Шаги:

1. Подключи GitHub repository к Render.
2. Создай Web Service.
3. Укажи Build Command и Start Command выше.
4. Добавь `BOT_TOKEN`, `WEBHOOK_BASE_URL`, `WEBHOOK_SECRET`.
5. Deploy.

На старте приложение автоматически выставляет Telegram webhook:

```text
WEBHOOK_BASE_URL + "/webhook"
```

## Health Check

```bash
curl https://telegram-planner-bot-render.onrender.com/health
```

Ожидаемый ответ:

```json
{"status":"healthy"}
```

## Cron Endpoint

Render Free может засыпать, поэтому бот не использует бесконечный polling loop. Для будущего cron можно вызывать:

```text
GET /cron/hourly-check?secret=WEBHOOK_SECRET
```

Ответ:

```json
{"status":"ok","checked":0,"notified":0}
```

## Storage Warning

Сейчас используется JSON storage:

```text
data/tasks.json
data/user_states.json
```

Папка `data/` создаётся автоматически и исключена из Git.

Важно: Render Free не предоставляет постоянный диск. JSON storage подходит только для тестирования. Для production нужно перейти на Postgres или другую внешнюю базу данных.

## Local Development

Создай `.env` на основе `.env.example`:

```bash
BOT_TOKEN=your-token-from-botfather
WEBHOOK_BASE_URL=https://your-public-url.example.com
WEBHOOK_SECRET=your-random-secret
```

Установи зависимости:

```bash
pip install -r requirements.txt
```

Запусти локально:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Для реального теста Telegram webhook локальный сервер должен быть доступен по публичному HTTPS URL, например через Cloudflare Tunnel или ngrok.

## Future

- Перенести storage на Postgres
- Добавить настоящие scheduled jobs
- Добавить роли, категории и приоритеты
- Добавить экспорт отчётов
