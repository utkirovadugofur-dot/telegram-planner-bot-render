import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { validateWebhookSecret, mainMenu } from "../src/router";
import { isOldCallback } from "../src/oneWindow";
import { hourKey, isPlanningHour } from "../src/datetime";
import { renderChart } from "../src/chartService";
import { renderReport } from "../src/reportService";
import { insertReminderLog } from "../src/reminderService";
import type { DbUser } from "../src/types";

describe("Cloudflare worker smoke checks", () => {
  it("validates Telegram webhook secret header", () => {
    const ok = new Request("https://worker.test/webhook", {
      headers: { "X-Telegram-Bot-Api-Secret-Token": "secret" }
    });
    const bad = new Request("https://worker.test/webhook", {
      headers: { "X-Telegram-Bot-Api-Secret-Token": "wrong" }
    });
    assert.equal(validateWebhookSecret(ok, "secret"), true);
    assert.equal(validateWebhookSecret(bad, "secret"), false);
  });

  it("/start menu contains required one-window actions", () => {
    const menu = mainMenu();
    assert.match(menu.text, /Personal Discipline Planner Bot/);
    assert.deepEqual(menu.keyboard?.inline_keyboard[0][0].callback_data, "task:add");
  });

  it("detects callback from an old message", () => {
    const user = userRow({ active_menu_message_id: 20 });
    assert.equal(isOldCallback(user, 19), true);
    assert.equal(isOldCallback(user, 20), false);
  });

  it("allows hourly planning checks only in Asia/Tashkent work window", () => {
    assert.equal(isPlanningHour(new Date("2026-07-10T03:00:00Z")), true);
    assert.equal(hourKey(new Date("2026-07-10T03:05:00Z")), "2026-07-10T08");
    assert.equal(isPlanningHour(new Date("2026-07-10T18:01:00Z")), false);
  });

  it("renders report with no data", () => {
    const report = renderReport({ total: 0, completed: 0, active: 0, overdue: 0, postponed: 0, cancelled: 0 }, "today");
    assert.match(report.text, /Всего задач: 0/);
  });

  it("renders chart no-data message", () => {
    const chart = renderChart("status", []);
    assert.match(chart.text, /Недостаточно данных/);
  });

  it("uses insert-or-ignore for reminder duplicate protection", async () => {
    const db = fakeDb();
    const first = await insertReminderLog(db as unknown as D1Database, 1, 2, "task", "reminder:2:test");
    const second = await insertReminderLog(db as unknown as D1Database, 1, 2, "task", "reminder:2:test");
    assert.equal(first, true);
    assert.equal(second, false);
  });

  it("contains D1 schema tables and indexes", () => {
    const schemaPath = decodeURIComponent(new URL("../schema.sql", import.meta.url).pathname).replace(/^\/([A-Za-z]:\/)/, "$1");
    const schema = readFileSync(schemaPath, "utf8");
    for (const table of ["users", "tasks", "task_history", "reminder_logs", "plan_check_logs"]) {
      assert.match(schema, new RegExp(`CREATE TABLE IF NOT EXISTS ${table}`));
    }
    assert.match(schema, /idx_tasks_user_status/);
    assert.match(schema, /UNIQUE\(user_id, hour_key\)/);
  });
});

function userRow(overrides: Partial<DbUser> = {}): DbUser {
  return {
    id: 1,
    telegram_id: "100",
    username: null,
    first_name: null,
    timezone: "Asia/Tashkent",
    active_menu_chat_id: "100",
    active_menu_message_id: null,
    active_window_version: 0,
    state: null,
    state_payload: null,
    temporary_media_message_id: null,
    created_at: "2026-07-10T00:00:00.000Z",
    updated_at: "2026-07-10T00:00:00.000Z",
    ...overrides
  };
}

function fakeDb() {
  const keys = new Set<string>();
  return {
    prepare() {
      let key = "";
      return {
        bind(_taskId: number, _userId: number, _type: string, _sentAt: string, uniqueKey: string) {
          key = uniqueKey;
          return this;
        },
        async run() {
          if (keys.has(key)) return { meta: { changes: 0 } };
          keys.add(key);
          return { meta: { changes: 1 } };
        }
      };
    }
  };
}
