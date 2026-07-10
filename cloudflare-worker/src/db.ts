import { DEFAULT_TIMEZONE } from "./constants";
import { nowIso } from "./datetime";
import type { DbUser, TelegramUserPayload } from "./types";

export async function getUserByTelegramId(db: D1Database, telegramId: string): Promise<DbUser | null> {
  return db.prepare("SELECT * FROM users WHERE telegram_id = ?").bind(telegramId).first<DbUser>();
}

export async function ensureUser(db: D1Database, telegramUser: TelegramUserPayload): Promise<DbUser> {
  const telegramId = String(telegramUser.id);
  const now = nowIso();
  await db
    .prepare(
      `INSERT INTO users (telegram_id, username, first_name, timezone, created_at, updated_at)
       VALUES (?, ?, ?, ?, ?, ?)
       ON CONFLICT(telegram_id) DO UPDATE SET
         username = excluded.username,
         first_name = excluded.first_name,
         updated_at = excluded.updated_at`
    )
    .bind(telegramId, telegramUser.username ?? null, telegramUser.first_name ?? null, DEFAULT_TIMEZONE, now, now)
    .run();
  const user = await getUserByTelegramId(db, telegramId);
  if (!user) throw new Error("Failed to load user after upsert");
  return user;
}

export async function setUserState(db: D1Database, userId: number, state: string | null, payload: unknown = null): Promise<void> {
  await db.prepare("UPDATE users SET state = ?, state_payload = ?, updated_at = ? WHERE id = ?").bind(state, payload === null ? null : JSON.stringify(payload), nowIso(), userId).run();
}

export function readStatePayload<T>(user: DbUser, fallback: T): T {
  if (!user.state_payload) return fallback;
  try {
    return JSON.parse(user.state_payload) as T;
  } catch {
    return fallback;
  }
}

export async function updateActiveWindow(db: D1Database, userId: number, chatId: number | string, messageId: number): Promise<void> {
  await db
    .prepare(
      `UPDATE users
       SET active_menu_chat_id = ?, active_menu_message_id = ?, active_window_version = COALESCE(active_window_version, 0) + 1, updated_at = ?
       WHERE id = ?`
    )
    .bind(String(chatId), messageId, nowIso(), userId)
    .run();
}
