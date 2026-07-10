import { CATEGORY_LABELS, PRIORITY_LABELS, STATUSES } from "./constants";
import { combineDeadline, nowIso, parseDeadlineDate, reminderFromDeadline } from "./datetime";
import { backMainKeyboard, deadlineDateKeyboard, deadlineTimeKeyboard, durationKeyboard, reminderKeyboard, taskActionKeyboard } from "./keyboards";
import { readStatePayload, setUserState } from "./db";
import type { DbUser, Task, WindowContent } from "./types";

export interface DraftTask {
  title?: string;
  category?: string;
  priority?: string;
  estimated_minutes?: number;
  deadline_date?: string | null;
  deadline_at?: string | null;
}

export function askTitle(): WindowContent {
  return { text: "<b>📌 Напиши задачу</b>\n\nExample:\nОтчет по ТАСК" };
}

export async function createTask(db: D1Database, userId: number, draft: DraftTask): Promise<Task> {
  const now = nowIso();
  const result = await db
    .prepare(
      `INSERT INTO tasks (user_id, title, category, priority, status, estimated_minutes, deadline_at, reminder_at, created_at, updated_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
    )
    .bind(userId, draft.title ?? "Без названия", draft.category ?? null, draft.priority ?? "medium", STATUSES.ACTIVE, draft.estimated_minutes ?? null, draft.deadline_at ?? null, null, now, now)
    .run();
  const task = await getTask(db, Number(result.meta.last_row_id));
  if (!task) throw new Error("Failed to create task");
  return task;
}

export async function getTask(db: D1Database, taskId: number): Promise<Task | null> {
  return db.prepare("SELECT * FROM tasks WHERE id = ?").bind(taskId).first<Task>();
}

export async function listActiveTasks(db: D1Database, userId: number, limit = 10): Promise<Task[]> {
  const rows = await db.prepare("SELECT * FROM tasks WHERE user_id = ? AND status = ? ORDER BY COALESCE(deadline_at, '9999') ASC, id DESC LIMIT ?").bind(userId, STATUSES.ACTIVE, limit).all<Task>();
  return rows.results ?? [];
}

export async function listDueDeadlines(db: D1Database, userId: number): Promise<Task[]> {
  const rows = await db.prepare("SELECT * FROM tasks WHERE user_id = ? AND status = ? AND deadline_at IS NOT NULL ORDER BY deadline_at ASC LIMIT 10").bind(userId, STATUSES.ACTIVE).all<Task>();
  return rows.results ?? [];
}

export function renderTasks(tasks: Task[], title = "📋 Активные задачи"): WindowContent {
  if (tasks.length === 0) return { text: "📋 Активных задач нет.", keyboard: backMainKeyboard() };
  const lines = [title, ""];
  for (const task of tasks) {
    lines.push(`📌 ${task.title}`);
    lines.push(`🧩 ${label(CATEGORY_LABELS, task.category)}`);
    lines.push(`🔥 ${label(PRIORITY_LABELS, task.priority)}`);
    lines.push(`⏳ ${task.estimated_minutes ?? "-"} мин`);
    lines.push(`📅 ${task.deadline_at ?? "Без дедлайна"}`);
    lines.push("");
  }
  return { text: lines.join("\n").trim(), keyboard: taskActionKeyboard(tasks[0].id) };
}

export async function handleDraftText(db: D1Database, user: DbUser, text: string): Promise<WindowContent | null> {
  const payload = readStatePayload<DraftTask & { task_id?: number; reason?: string }>(user, {});
  if (user.state === "awaiting_title") {
    await setUserState(db, user.id, "awaiting_category", { ...payload, title: text.trim() });
    return { text: "🧩 Выбери категорию:" };
  }
  if (user.state === "awaiting_duration_manual") {
    const minutes = Number(text.replace(/\D/g, ""));
    await setUserState(db, user.id, "awaiting_deadline_date", { ...payload, estimated_minutes: Number.isFinite(minutes) && minutes > 0 ? minutes : 30 });
    return { text: "📅 Выбери дедлайн:", keyboard: deadlineDateKeyboard() };
  }
  if (user.state === "awaiting_deadline_date_manual") {
    await setUserState(db, user.id, "awaiting_deadline_time", { ...payload, deadline_date: text.trim() });
    return { text: "⏰ Выбери время дедлайна:", keyboard: deadlineTimeKeyboard() };
  }
  if (user.state === "awaiting_completion_comment" && payload.task_id) {
    const task = await completeTask(db, user.id, payload.task_id, text.trim());
    await setUserState(db, user.id, null);
    return { text: `✅ Задача выполнена\n\n📌 ${task?.title ?? "Задача"}\n📝 Комментарий: ${text.trim()}\n\nХорошо. Один шаг закрыт — двигаемся дальше.`, keyboard: backMainKeyboard() };
  }
  if (user.state === "awaiting_postpone_reason" && payload.task_id) {
    await setUserState(db, user.id, "awaiting_postpone_date", { ...payload, reason: text.trim() });
    return { text: "Причина сохранена.\n\nНо перенос без действия ничего не решает. Поставь новый срок и закрой задачу, иначе она так и останется хвостом.\n\n📅 Введи новый срок в формате YYYY-MM-DD.", keyboard: backMainKeyboard() };
  }
  if (user.state === "awaiting_postpone_date" && payload.task_id) {
    await postponeTask(db, user.id, payload.task_id, payload.reason ?? "Перенос", `${text.trim()}T23:59:00+05:00`);
    await setUserState(db, user.id, null);
    return { text: "🔁 Срок обновлён.", keyboard: backMainKeyboard() };
  }
  return null;
}

export async function applyTaskCallback(db: D1Database, user: DbUser, data: string): Promise<WindowContent | null> {
  const payload = readStatePayload<DraftTask>(user, {});
  if (data === "task:add") {
    await setUserState(db, user.id, "awaiting_title", {});
    return askTitle();
  }
  if (data.startsWith("task:category:")) {
    await setUserState(db, user.id, "awaiting_priority", { ...payload, category: data.split(":")[2] });
    return { text: "🔥 Выбери приоритет:" };
  }
  if (data.startsWith("task:priority:")) {
    await setUserState(db, user.id, "awaiting_duration", { ...payload, priority: data.split(":")[2] });
    return { text: "⏳ Сколько времени нужно?", keyboard: durationKeyboard() };
  }
  if (data === "task:duration:manual") {
    await setUserState(db, user.id, "awaiting_duration_manual", payload);
    return { text: "⏳ Введи длительность в минутах.", keyboard: backMainKeyboard() };
  }
  if (data.startsWith("task:duration:")) {
    await setUserState(db, user.id, "awaiting_deadline_date", { ...payload, estimated_minutes: Number(data.split(":")[2]) });
    return { text: "📅 Выбери дедлайн:", keyboard: deadlineDateKeyboard() };
  }
  if (data === "task:deadline_date:manual") {
    await setUserState(db, user.id, "awaiting_deadline_date_manual", payload);
    return { text: "📅 Введи дату в формате YYYY-MM-DD.", keyboard: backMainKeyboard() };
  }
  if (data.startsWith("task:deadline_date:")) {
    const deadline_date = parseDeadlineDate(data.split(":")[2]);
    const nextPayload = { ...payload, deadline_date };
    if (!deadline_date) {
      await setUserState(db, user.id, "awaiting_reminder", { ...nextPayload, deadline_at: null });
      return { text: "🔔 Выбери напоминание:", keyboard: reminderKeyboard() };
    }
    await setUserState(db, user.id, "awaiting_deadline_time", nextPayload);
    return { text: "⏰ Выбери время дедлайна:", keyboard: deadlineTimeKeyboard() };
  }
  if (data.startsWith("task:deadline_time:")) {
    const deadline_at = combineDeadline(payload.deadline_date ?? null, data.split(":").slice(2).join(":"));
    await setUserState(db, user.id, "awaiting_reminder", { ...payload, deadline_at });
    return { text: "🔔 Выбери напоминание:", keyboard: reminderKeyboard() };
  }
  if (data.startsWith("task:reminder:")) {
    const reminder_at = reminderFromDeadline(payload.deadline_at ?? null, data.split(":")[2]);
    const task = await createTask(db, user.id, payload);
    await db.prepare("UPDATE tasks SET reminder_at = ?, updated_at = ? WHERE id = ?").bind(reminder_at, nowIso(), task.id).run();
    await setUserState(db, user.id, null);
    return {
      text: `✅ План создан\n\n📌 Задача: ${task.title}\n🧩 Категория: ${label(CATEGORY_LABELS, task.category)}\n🔥 Приоритет: ${label(PRIORITY_LABELS, task.priority)}\n⏳ Время на выполнение: ${task.estimated_minutes ?? "-"} мин\n📅 Дедлайн: ${payload.deadline_at ?? "Без дедлайна"}\n🔔 Напоминание: ${reminder_at ?? "Без напоминания"}`,
      keyboard: backMainKeyboard()
    };
  }
  if (data.startsWith("task:complete:")) {
    await setUserState(db, user.id, "awaiting_completion_comment", { task_id: Number(data.split(":")[2]) });
    return { text: "📝 Напиши комментарий по выполнению.", keyboard: backMainKeyboard() };
  }
  if (data.startsWith("task:cancel:")) {
    await cancelTask(db, user.id, Number(data.split(":")[2]));
    await setUserState(db, user.id, null);
    return { text: "❌ Задача отменена\n\nЕсли задача больше не нужна — нормально. Если ты просто избегаешь её, лучше перенеси и закрой позже.", keyboard: backMainKeyboard() };
  }
  if (data.startsWith("task:postpone:")) {
    await setUserState(db, user.id, "awaiting_postpone_reason", { task_id: Number(data.split(":")[2]) });
    return { text: "🔁 Напиши причину переноса.", keyboard: backMainKeyboard() };
  }
  return null;
}

export async function completeTask(db: D1Database, userId: number, taskId: number, comment: string): Promise<Task | null> {
  await db.prepare("UPDATE tasks SET status = ?, completed_at = ?, completion_comment = ?, updated_at = ? WHERE id = ? AND user_id = ?").bind(STATUSES.COMPLETED, nowIso(), comment, nowIso(), taskId, userId).run();
  await addHistory(db, taskId, "completed", null, STATUSES.COMPLETED, comment);
  return getTask(db, taskId);
}

export async function cancelTask(db: D1Database, userId: number, taskId: number): Promise<void> {
  await db.prepare("UPDATE tasks SET status = ?, updated_at = ? WHERE id = ? AND user_id = ?").bind(STATUSES.CANCELLED, nowIso(), taskId, userId).run();
  await addHistory(db, taskId, "cancelled", null, STATUSES.CANCELLED, null);
}

export async function postponeTask(db: D1Database, userId: number, taskId: number, reason: string, deadlineAt: string): Promise<void> {
  await db.prepare("UPDATE tasks SET deadline_at = ?, postponed_count = postponed_count + 1, updated_at = ? WHERE id = ? AND user_id = ?").bind(deadlineAt, nowIso(), taskId, userId).run();
  await addHistory(db, taskId, "postponed", null, deadlineAt, reason);
}

export async function markOverdueTasks(db: D1Database, now = new Date()): Promise<number> {
  const result = await db.prepare("UPDATE tasks SET status = ?, updated_at = ? WHERE status = ? AND deadline_at IS NOT NULL AND deadline_at < ?").bind(STATUSES.OVERDUE, nowIso(now), STATUSES.ACTIVE, nowIso(now)).run();
  return result.meta.changes ?? 0;
}

async function addHistory(db: D1Database, taskId: number, eventType: string, oldValue: string | null, newValue: string | null, comment: string | null): Promise<void> {
  await db.prepare("INSERT INTO task_history (task_id, event_type, old_value, new_value, comment, created_at) VALUES (?, ?, ?, ?, ?, ?)").bind(taskId, eventType, oldValue, newValue, comment, nowIso()).run();
}

function label(labels: Record<string, string>, value: string | null): string {
  if (!value) return "-";
  return labels[value] ?? value;
}
