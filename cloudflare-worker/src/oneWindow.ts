import { OLD_MENU_MESSAGE } from "./constants";
import { updateActiveWindow } from "./db";
import type { DbUser, TelegramClient, TelegramMessage, WindowContent } from "./types";

export function isOldCallback(user: DbUser, messageId?: number): boolean {
  return Boolean(user.active_menu_message_id && messageId && user.active_menu_message_id !== messageId);
}

export async function renderWindow(
  db: D1Database,
  telegram: TelegramClient,
  user: DbUser,
  chatId: number | string,
  content: WindowContent,
  forceNew = false
): Promise<TelegramMessage | null> {
  const oldChatId = user.active_menu_chat_id;
  const oldMessageId = user.active_menu_message_id;
  if (!forceNew && oldChatId && oldMessageId) {
    return telegram.editMessageText(oldChatId, oldMessageId, content.text, content.keyboard);
  }
  if (oldChatId && oldMessageId) {
    await telegram.editMessageReplyMarkup(oldChatId, oldMessageId).catch(() => undefined);
  }
  const sent = await telegram.sendMessage(chatId, content.text, content.keyboard);
  await updateActiveWindow(db, user.id, sent.chat.id, sent.message_id);
  return sent;
}

export async function answerOldCallback(telegram: TelegramClient, callbackQueryId: string, chatId?: number | string, messageId?: number): Promise<void> {
  if (chatId && messageId) await telegram.editMessageReplyMarkup(chatId, messageId).catch(() => undefined);
  await telegram.answerCallbackQuery(callbackQueryId, OLD_MENU_MESSAGE, true);
}
