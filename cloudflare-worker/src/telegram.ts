import type { Env, InlineKeyboardMarkup, TelegramClient, TelegramMessage } from "./types";

async function callTelegram<T>(env: Env, method: string, payload: Record<string, unknown>): Promise<T> {
  const response = await fetch(`https://api.telegram.org/bot${env.BOT_TOKEN}/${method}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload)
  });
  const data = (await response.json()) as { ok: boolean; result?: T; description?: string };
  if (!data.ok) {
    throw new Error(`Telegram ${method} failed: ${data.description ?? response.statusText}`);
  }
  return data.result as T;
}

export function createTelegramClient(env: Env): TelegramClient {
  return {
    sendMessage(chatId, text, replyMarkup) {
      return callTelegram<TelegramMessage>(env, "sendMessage", { chat_id: chatId, text, parse_mode: "HTML", reply_markup: replyMarkup });
    },
    async editMessageText(chatId, messageId, text, replyMarkup) {
      try {
        return await callTelegram<TelegramMessage>(env, "editMessageText", { chat_id: chatId, message_id: messageId, text, parse_mode: "HTML", reply_markup: replyMarkup });
      } catch (error) {
        if (String(error).includes("message is not modified")) return null;
        throw error;
      }
    },
    editMessageReplyMarkup(chatId, messageId, replyMarkup?: InlineKeyboardMarkup) {
      return callTelegram(env, "editMessageReplyMarkup", { chat_id: chatId, message_id: messageId, reply_markup: replyMarkup ?? { inline_keyboard: [] } });
    },
    answerCallbackQuery(callbackQueryId, text, showAlert = false) {
      return callTelegram(env, "answerCallbackQuery", { callback_query_id: callbackQueryId, text, show_alert: showAlert });
    },
    deleteMessage(chatId, messageId) {
      return callTelegram(env, "deleteMessage", { chat_id: chatId, message_id: messageId });
    },
    setWebhook(url, secretToken) {
      return callTelegram(env, "setWebhook", { url, secret_token: secretToken, allowed_updates: ["message", "callback_query"] });
    }
  };
}
