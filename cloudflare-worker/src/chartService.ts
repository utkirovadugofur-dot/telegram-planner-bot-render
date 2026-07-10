import { chartKeyboard } from "./keyboards";
import type { WindowContent } from "./types";

export type ChartType = "status" | "category" | "priority" | "completed7";
export interface ChartRow {
  label: string;
  count: number;
}

export async function getChartRows(db: D1Database, userId: number, type: ChartType): Promise<ChartRow[]> {
  if (type === "completed7") {
    const rows = await db.prepare("SELECT substr(completed_at, 1, 10) AS label, COUNT(*) AS count FROM tasks WHERE user_id = ? AND status = 'completed' AND completed_at >= datetime('now', '-7 days') GROUP BY substr(completed_at, 1, 10) ORDER BY label").bind(userId).all<ChartRow>();
    return rows.results ?? [];
  }
  const column = type === "status" ? "status" : type === "category" ? "category" : "priority";
  const rows = await db.prepare(`SELECT COALESCE(${column}, '-') AS label, COUNT(*) AS count FROM tasks WHERE user_id = ? GROUP BY ${column} ORDER BY count DESC`).bind(userId).all<ChartRow>();
  return rows.results ?? [];
}

export function renderChart(type: ChartType, rows: ChartRow[]): WindowContent {
  if (rows.length === 0 || rows.every((row) => row.count === 0)) return { text: "Недостаточно данных для диаграммы.", keyboard: chartKeyboard() };
  const title = type === "status" ? "📈 Диаграмма по статусам" : type === "category" ? "📈 Диаграмма по категориям" : type === "priority" ? "📈 Диаграмма по приоритетам" : "📈 Выполнено за 7 дней";
  const max = Math.max(...rows.map((row) => row.count), 1);
  const lines = [title, ""];
  for (const row of rows) {
    const width = Math.max(1, Math.round((row.count / max) * 10));
    lines.push(`${formatLabel(row.label).padEnd(16, " ")} ${"█".repeat(width)} ${row.count}`);
  }
  return { text: lines.join("\n"), keyboard: chartKeyboard() };
}

function formatLabel(label: string): string {
  const labels: Record<string, string> = {
    active: "📌 Активные",
    completed: "✅ Выполнено",
    overdue: "⏰ Просроченные",
    cancelled: "❌ Отменённые",
    study: "📊 Учёба",
    work: "💼 Работа",
    growth: "🧠 Развитие",
    personal: "🏠 Личное",
    health: "💪 Здоровье",
    other: "📌 Другое",
    low: "🟢 low",
    medium: "🟡 medium",
    high: "🔴 high",
    urgent: "🔥 urgent"
  };
  return labels[label] ?? label;
}
