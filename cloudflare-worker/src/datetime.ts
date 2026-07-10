import { TASHKENT_UTC_OFFSET_HOURS } from "./constants";

export function nowIso(date = new Date()): string {
  return date.toISOString();
}

export function toTashkent(date: Date): Date {
  return new Date(date.getTime() + TASHKENT_UTC_OFFSET_HOURS * 60 * 60 * 1000);
}

export function tashkentHour(date: Date): number {
  return toTashkent(date).getUTCHours();
}

export function isPlanningHour(date: Date): boolean {
  const hour = tashkentHour(date);
  return hour >= 8 && hour <= 22;
}

export function hourKey(date: Date): string {
  const local = toTashkent(date);
  const y = local.getUTCFullYear();
  const m = String(local.getUTCMonth() + 1).padStart(2, "0");
  const d = String(local.getUTCDate()).padStart(2, "0");
  const h = String(local.getUTCHours()).padStart(2, "0");
  return `${y}-${m}-${d}T${h}`;
}

export function parseDeadlineDate(choice: string, now = new Date()): string | null {
  if (choice === "none") return null;
  const local = toTashkent(now);
  if (choice === "tomorrow") local.setUTCDate(local.getUTCDate() + 1);
  if (choice === "week") local.setUTCDate(local.getUTCDate() + (7 - local.getUTCDay() || 7));
  return `${local.getUTCFullYear()}-${String(local.getUTCMonth() + 1).padStart(2, "0")}-${String(local.getUTCDate()).padStart(2, "0")}`;
}

export function combineDeadline(datePart: string | null, timePart: string | null): string | null {
  if (!datePart) return null;
  if (!timePart || timePart === "none") return `${datePart}T23:59:00+05:00`;
  return `${datePart}T${timePart}:00+05:00`;
}

export function reminderFromDeadline(deadlineAt: string | null, reminderChoice: string): string | null {
  if (!deadlineAt || reminderChoice === "none") return null;
  const deadline = new Date(deadlineAt);
  if (reminderChoice === "morning") {
    return `${deadlineAt.slice(0, 10)}T08:00:00+05:00`;
  }
  const minutes = Number(reminderChoice);
  if (!Number.isFinite(minutes)) return null;
  return new Date(deadline.getTime() - minutes * 60 * 1000).toISOString();
}
