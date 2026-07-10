export const SERVICE_NAME = "plannerfor-oktam-cloudflare-worker";
export const DEFAULT_TIMEZONE = "Asia/Tashkent";
export const TASHKENT_UTC_OFFSET_HOURS = 5;
export const OLD_MENU_MESSAGE = "Это старое меню. Используй последнее окно управления.";

export const STATUSES = {
  ACTIVE: "active",
  COMPLETED: "completed",
  CANCELLED: "cancelled",
  OVERDUE: "overdue"
} as const;

export const CATEGORY_LABELS: Record<string, string> = {
  study: "📊 Учёба",
  work: "💼 Работа",
  growth: "🧠 Развитие",
  personal: "🏠 Личное",
  health: "💪 Здоровье",
  other: "📌 Другое"
};

export const PRIORITY_LABELS: Record<string, string> = {
  low: "🟢 low",
  medium: "🟡 medium",
  high: "🔴 high",
  urgent: "🔥 urgent"
};
