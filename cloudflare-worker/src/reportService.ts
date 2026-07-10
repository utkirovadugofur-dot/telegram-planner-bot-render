import { STATUSES } from "./constants";
import { reportKeyboard } from "./keyboards";
import type { WindowContent } from "./types";

export type ReportPeriod = "today" | "week" | "month";

export interface ReportCounts {
  total: number;
  completed: number;
  active: number;
  overdue: number;
  postponed: number;
  cancelled: number;
}

export async function getReportCounts(db: D1Database, userId: number, period: ReportPeriod): Promise<ReportCounts> {
  const row = await db
    .prepare(
      `SELECT COUNT(*) AS total,
        SUM(CASE WHEN status = ? THEN 1 ELSE 0 END) AS completed,
        SUM(CASE WHEN status = ? THEN 1 ELSE 0 END) AS active,
        SUM(CASE WHEN status = ? THEN 1 ELSE 0 END) AS overdue,
        SUM(CASE WHEN postponed_count > 0 THEN 1 ELSE 0 END) AS postponed,
        SUM(CASE WHEN status = ? THEN 1 ELSE 0 END) AS cancelled
       FROM tasks WHERE user_id = ? AND created_at >= ?`
    )
    .bind(STATUSES.COMPLETED, STATUSES.ACTIVE, STATUSES.OVERDUE, STATUSES.CANCELLED, userId, periodStart(period))
    .first<Record<string, number | null>>();
  return {
    total: row?.total ?? 0,
    completed: row?.completed ?? 0,
    active: row?.active ?? 0,
    overdue: row?.overdue ?? 0,
    postponed: row?.postponed ?? 0,
    cancelled: row?.cancelled ?? 0
  };
}

export function renderReport(counts: ReportCounts, period: ReportPeriod): WindowContent {
  const label = period === "today" ? "сегодня" : period === "week" ? "неделя" : "месяц";
  return {
    text: `📊 Отчёт по задачам\n\nПериод: ${label}\n\nВсего задач: ${counts.total}\n✅ Выполнено: ${counts.completed}\n📌 Активные: ${counts.active}\n⏰ Просроченные: ${counts.overdue}\n🔁 Перенесённые: ${counts.postponed}\n❌ Отменённые: ${counts.cancelled}`,
    keyboard: reportKeyboard()
  };
}

function periodStart(period: ReportPeriod): string {
  const now = new Date();
  if (period === "today") now.setUTCHours(0, 0, 0, 0);
  if (period === "week") now.setUTCDate(now.getUTCDate() - 7);
  if (period === "month") now.setUTCMonth(now.getUTCMonth() - 1);
  return now.toISOString();
}
