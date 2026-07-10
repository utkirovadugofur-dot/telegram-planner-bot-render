import { hourKey, isPlanningHour, nowIso } from "./datetime";
import { hourlyKeyboard } from "./keyboards";
import { renderWindow } from "./oneWindow";
import { STATUSES } from "./constants";
import type { DbUser, Task, TelegramClient } from "./types";

export async function sendDueReminders(db: D1Database, telegram: TelegramClient, now = new Date()): Promise<number> {
  const rows = await db
    .prepare(
      `SELECT tasks.*, users.telegram_id
       FROM tasks
       JOIN users ON users.id = tasks.user_id
       WHERE tasks.status = ? AND tasks.reminder_at IS NOT NULL AND tasks.reminder_at <= ?
       LIMIT 50`
    )
    .bind(STATUSES.ACTIVE, nowIso(now))
    .all<Task & { telegram_id: string }>();
  let sent = 0;
  for (const task of rows.results ?? []) {
    const uniqueKey = `reminder:${task.id}:${task.reminder_at}`;
    const inserted = await insertReminderLog(db, task.user_id, task.id, "task", uniqueKey, now);
    if (!inserted) continue;
    await telegram.sendMessage(task.telegram_id, `🔔 Напоминание\n\n📌 ${task.title}\n🔥 Приоритет: ${task.priority ?? "-"}\n📅 Дедлайн: ${task.deadline_at ?? "Без дедлайна"}`);
    sent += 1;
  }
  return sent;
}

export async function insertReminderLog(db: D1Database, userId: number, taskId: number, reminderType: string, uniqueKey: string, now = new Date()): Promise<boolean> {
  const result = await db.prepare("INSERT OR IGNORE INTO reminder_logs (task_id, user_id, reminder_type, sent_at, unique_key) VALUES (?, ?, ?, ?, ?)").bind(taskId, userId, reminderType, nowIso(now), uniqueKey).run();
  return (result.meta.changes ?? 0) > 0;
}

export async function sendHourlyChecks(db: D1Database, telegram: TelegramClient, now = new Date()): Promise<number> {
  if (!isPlanningHour(now)) return 0;
  const key = hourKey(now);
  const rows = await db.prepare("SELECT * FROM users WHERE state IS NULL OR state = '' LIMIT 200").all<DbUser>();
  let sent = 0;
  for (const user of rows.results ?? []) {
    const inserted = await db.prepare("INSERT OR IGNORE INTO plan_check_logs (user_id, hour_key, sent_at) VALUES (?, ?, ?)").bind(user.id, key, nowIso(now)).run();
    if ((inserted.meta.changes ?? 0) === 0) continue;
    await renderWindow(db, telegram, user, user.telegram_id, {
      text: "🕐 Проверка планов\n\nЕсть новые планы, которые нужно зафиксировать?",
      keyboard: hourlyKeyboard()
    });
    sent += 1;
  }
  return sent;
}
