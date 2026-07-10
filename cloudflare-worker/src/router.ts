import { SERVICE_NAME } from "./constants";
import { createTelegramClient } from "./telegram";
import { ensureUser, setUserState } from "./db";
import { categoryKeyboard, mainMenuKeyboard, priorityKeyboard } from "./keyboards";
import { answerOldCallback, isOldCallback, renderWindow } from "./oneWindow";
import { applyTaskCallback, askTitle, handleDraftText, listActiveTasks, listDueDeadlines, renderTasks } from "./taskService";
import { getReportCounts, renderReport, type ReportPeriod } from "./reportService";
import { getChartRows, renderChart, type ChartType } from "./chartService";
import type { Env, TelegramCallbackQuery, TelegramClient, TelegramMessage, TelegramUpdate, WindowContent } from "./types";

export function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json" } });
}

export function validateWebhookSecret(request: Request, expected: string): boolean {
  return request.headers.get("X-Telegram-Bot-Api-Secret-Token") === expected;
}

export async function routeRequest(request: Request, env: Env): Promise<Response> {
  const url = new URL(request.url);
  const telegram = createTelegramClient(env);
  if (request.method === "GET" && url.pathname === "/") return json({ status: "ok", service: SERVICE_NAME });
  if (request.method === "GET" && url.pathname === "/health") return json({ status: "healthy" });
  if (request.method === "GET" && url.pathname === "/set-webhook") {
    if (url.searchParams.get("secret") !== env.WEBHOOK_SECRET) return json({ error: "unauthorized" }, 401);
    const webhookUrl = `${url.origin}/webhook`;
    await telegram.setWebhook(webhookUrl, env.WEBHOOK_SECRET);
    return json({ status: "ok", webhook: webhookUrl });
  }
  if (request.method === "POST" && url.pathname === "/webhook") {
    if (!validateWebhookSecret(request, env.WEBHOOK_SECRET)) return json({ error: "unauthorized" }, 401);
    await handleUpdate(env.DB, telegram, (await request.json()) as TelegramUpdate);
    return json({ ok: true });
  }
  return json({ error: "not found" }, 404);
}

export async function handleUpdate(db: D1Database, telegram: TelegramClient, update: TelegramUpdate): Promise<void> {
  if (update.message) await handleMessage(db, telegram, update.message);
  if (update.callback_query) await handleCallback(db, telegram, update.callback_query);
}

async function handleMessage(db: D1Database, telegram: TelegramClient, message: TelegramMessage): Promise<void> {
  if (!message.from || !message.text) return;
  let user = await ensureUser(db, message.from);
  const chatId = message.chat.id;
  const text = message.text.trim();
  if (text.startsWith("/start")) {
    await setUserState(db, user.id, null);
    user = await ensureUser(db, message.from);
    await renderWindow(db, telegram, user, chatId, mainMenu(), true);
    return;
  }
  if (text.startsWith("/help")) {
    await renderWindow(db, telegram, user, chatId, { text: helpText(), keyboard: mainMenuKeyboard() });
    return;
  }
  if (text.startsWith("/add")) {
    await setUserState(db, user.id, "awaiting_title", {});
    await renderWindow(db, telegram, user, chatId, askTitle());
    return;
  }
  if (text.startsWith("/list")) {
    await renderWindow(db, telegram, user, chatId, renderTasks(await listActiveTasks(db, user.id)));
    return;
  }
  if (text.startsWith("/report")) {
    await renderWindow(db, telegram, user, chatId, renderReport(await getReportCounts(db, user.id, "today"), "today"));
    return;
  }
  if (text.startsWith("/clear")) {
    await db.prepare("DELETE FROM tasks WHERE user_id = ?").bind(user.id).run();
    await setUserState(db, user.id, null);
    await renderWindow(db, telegram, user, chatId, { text: "🧹 Задачи очищены.", keyboard: mainMenuKeyboard() });
    return;
  }
  const content = await handleDraftText(db, user, text);
  await renderWindow(db, telegram, user, chatId, content ? normalizeDraftKeyboard(user.state, content) : mainMenu());
}

async function handleCallback(db: D1Database, telegram: TelegramClient, callback: TelegramCallbackQuery): Promise<void> {
  const message = callback.message;
  const user = await ensureUser(db, callback.from);
  if (isOldCallback(user, message?.message_id)) {
    await answerOldCallback(telegram, callback.id, message?.chat.id, message?.message_id);
    return;
  }
  const data = callback.data ?? "";
  await telegram.answerCallbackQuery(callback.id);
  const chatId = message?.chat.id ?? user.telegram_id;
  if (data === "menu:main" || data === "hourly:ok" || data === "settings") {
    if (data === "hourly:ok") await db.prepare("UPDATE plan_check_logs SET response = ? WHERE user_id = ? AND response IS NULL").bind("ok", user.id).run();
    if (data === "settings") {
      await renderWindow(db, telegram, user, chatId, { text: "⚙️ Настройки\n\nЧасовой пояс: Asia/Tashkent", keyboard: mainMenuKeyboard() });
      return;
    }
    await setUserState(db, user.id, null);
    await renderWindow(db, telegram, user, chatId, mainMenu());
    return;
  }
  if (data === "tasks:list") {
    await renderWindow(db, telegram, user, chatId, renderTasks(await listActiveTasks(db, user.id)));
    return;
  }
  if (data === "tasks:deadlines") {
    await renderWindow(db, telegram, user, chatId, renderTasks(await listDueDeadlines(db, user.id), "⏰ Ближайшие дедлайны"));
    return;
  }
  if (data.startsWith("report:")) {
    const period = data.split(":")[1] as ReportPeriod;
    await renderWindow(db, telegram, user, chatId, renderReport(await getReportCounts(db, user.id, period), period));
    return;
  }
  if (data.startsWith("chart:")) {
    const type = data.split(":")[1] as ChartType;
    await renderWindow(db, telegram, user, chatId, renderChart(type, await getChartRows(db, user.id, type)));
    return;
  }
  const taskContent = await applyTaskCallback(db, user, data);
  if (taskContent) await renderWindow(db, telegram, user, chatId, normalizeTaskCallbackKeyboard(data, taskContent));
}

export function mainMenu(): WindowContent {
  return {
    text: "👋 Personal Discipline Planner Bot\n\nЯ помогаю планировать задачи, напоминаю о дедлайнах, каждый час спрашиваю новые планы, проверяю выполнение и показываю отчёты.\n\nВыбери действие:",
    keyboard: mainMenuKeyboard()
  };
}

function normalizeTaskCallbackKeyboard(data: string, content: WindowContent): WindowContent {
  if (data.startsWith("task:category:")) return { ...content, keyboard: priorityKeyboard() };
  return content;
}

function normalizeDraftKeyboard(state: string | null, content: WindowContent): WindowContent {
  if (state === "awaiting_title") return { ...content, keyboard: categoryKeyboard() };
  return content;
}

function helpText(): string {
  return "/start - главное меню\n/help - помощь\n/add - создать план\n/list - активные задачи\n/report - отчёт\n/clear - очистить задачи";
}
