export interface Env {
  BOT_TOKEN: string;
  WEBHOOK_SECRET: string;
  DB: D1Database;
}

export interface TelegramUserPayload {
  id: number;
  is_bot?: boolean;
  first_name?: string;
  username?: string;
}

export interface TelegramMessage {
  message_id: number;
  chat: { id: number | string; type?: string };
  from?: TelegramUserPayload;
  text?: string;
}

export interface TelegramCallbackQuery {
  id: string;
  from: TelegramUserPayload;
  message?: TelegramMessage;
  data?: string;
}

export interface TelegramUpdate {
  update_id: number;
  message?: TelegramMessage;
  callback_query?: TelegramCallbackQuery;
}

export interface InlineButton {
  text: string;
  callback_data: string;
}

export interface InlineKeyboardMarkup {
  inline_keyboard: InlineButton[][];
}

export interface DbUser {
  id: number;
  telegram_id: string;
  username: string | null;
  first_name: string | null;
  timezone: string;
  active_menu_chat_id: string | null;
  active_menu_message_id: number | null;
  active_window_version: number;
  state: string | null;
  state_payload: string | null;
  temporary_media_message_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface Task {
  id: number;
  user_id: number;
  title: string;
  description: string | null;
  category: string | null;
  priority: string | null;
  status: string | null;
  estimated_minutes: number | null;
  deadline_at: string | null;
  reminder_at: string | null;
  completed_at: string | null;
  completion_comment: string | null;
  fail_reason: string | null;
  postponed_count: number;
  created_at: string;
  updated_at: string;
}

export interface WindowContent {
  text: string;
  keyboard?: InlineKeyboardMarkup;
}

export interface TelegramClient {
  sendMessage(chatId: number | string, text: string, replyMarkup?: InlineKeyboardMarkup): Promise<TelegramMessage>;
  editMessageText(chatId: number | string, messageId: number, text: string, replyMarkup?: InlineKeyboardMarkup): Promise<TelegramMessage | null>;
  editMessageReplyMarkup(chatId: number | string, messageId: number, replyMarkup?: InlineKeyboardMarkup): Promise<unknown>;
  answerCallbackQuery(callbackQueryId: string, text?: string, showAlert?: boolean): Promise<unknown>;
  deleteMessage(chatId: number | string, messageId: number): Promise<unknown>;
  setWebhook(url: string, secretToken: string): Promise<unknown>;
}
