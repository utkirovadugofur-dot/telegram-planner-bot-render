import { routeRequest } from "./router";
import { createTelegramClient } from "./telegram";
import { markOverdueTasks } from "./taskService";
import { sendDueReminders, sendHourlyChecks } from "./reminderService";
import type { Env } from "./types";

export default {
  fetch(request: Request, env: Env): Promise<Response> {
    return routeRequest(request, env);
  },
  async scheduled(_event: ScheduledEvent, env: Env): Promise<void> {
    const telegram = createTelegramClient(env);
    await sendDueReminders(env.DB, telegram);
    await markOverdueTasks(env.DB);
    await sendHourlyChecks(env.DB, telegram);
  }
};
