import type { InlineKeyboardMarkup } from "./types";

export function kb(rows: Array<Array<[string, string]>>): InlineKeyboardMarkup {
  return { inline_keyboard: rows.map((row) => row.map(([text, callback_data]) => ({ text, callback_data }))) };
}

export const mainMenuKeyboard = () =>
  kb([
    [["➕ Создать план", "task:add"], ["📋 Активные задачи", "tasks:list"]],
    [["⏰ Ближайшие дедлайны", "tasks:deadlines"], ["📊 Отчёт", "report:today"]],
    [["📈 Диаграммы", "chart:status"], ["⚙️ Настройки", "settings"]]
  ]);

export const categoryKeyboard = () =>
  kb([
    [["📊 Учёба", "task:category:study"], ["💼 Работа", "task:category:work"]],
    [["🧠 Развитие", "task:category:growth"], ["🏠 Личное", "task:category:personal"]],
    [["💪 Здоровье", "task:category:health"], ["📌 Другое", "task:category:other"]]
  ]);

export const priorityKeyboard = () =>
  kb([
    [["🟢 low", "task:priority:low"], ["🟡 medium", "task:priority:medium"]],
    [["🔴 high", "task:priority:high"], ["🔥 urgent", "task:priority:urgent"]]
  ]);

export const durationKeyboard = () =>
  kb([
    [["15 мин", "task:duration:15"], ["30 мин", "task:duration:30"], ["45 мин", "task:duration:45"]],
    [["1 час", "task:duration:60"], ["2 часа", "task:duration:120"], ["3 часа", "task:duration:180"]],
    [["Ввести вручную", "task:duration:manual"]]
  ]);

export const deadlineDateKeyboard = () =>
  kb([
    [["Сегодня", "task:deadline_date:today"], ["Завтра", "task:deadline_date:tomorrow"]],
    [["На этой неделе", "task:deadline_date:week"], ["Выбрать дату", "task:deadline_date:manual"]],
    [["Без дедлайна", "task:deadline_date:none"]]
  ]);

export const deadlineTimeKeyboard = () =>
  kb([
    [["08:00", "task:deadline_time:08:00"], ["09:00", "task:deadline_time:09:00"], ["10:00", "task:deadline_time:10:00"], ["11:00", "task:deadline_time:11:00"]],
    [["12:00", "task:deadline_time:12:00"], ["13:00", "task:deadline_time:13:00"], ["14:00", "task:deadline_time:14:00"], ["15:00", "task:deadline_time:15:00"]],
    [["16:00", "task:deadline_time:16:00"], ["17:00", "task:deadline_time:17:00"], ["18:00", "task:deadline_time:18:00"], ["19:00", "task:deadline_time:19:00"]],
    [["20:00", "task:deadline_time:20:00"], ["21:00", "task:deadline_time:21:00"], ["22:00", "task:deadline_time:22:00"], ["23:00", "task:deadline_time:23:00"]],
    [["Без времени", "task:deadline_time:none"]]
  ]);

export const reminderKeyboard = () =>
  kb([
    [["За 10 минут", "task:reminder:10"], ["За 30 минут", "task:reminder:30"]],
    [["За 1 час", "task:reminder:60"], ["За 2 часа", "task:reminder:120"]],
    [["Утром в день дедлайна", "task:reminder:morning"]],
    [["Без напоминания", "task:reminder:none"]]
  ]);

export const reportKeyboard = () =>
  kb([
    [["📅 Сегодня", "report:today"], ["📅 Неделя", "report:week"], ["📅 Месяц", "report:month"]],
    [["📈 Диаграммы", "chart:status"], ["🏠 Главное меню", "menu:main"]]
  ]);

export const chartKeyboard = () =>
  kb([
    [["📊 По статусам", "chart:status"], ["🧩 По категориям", "chart:category"]],
    [["🔥 По приоритетам", "chart:priority"], ["📅 За 7 дней", "chart:completed7"]],
    [["⬅️ К отчёту", "report:today"], ["🏠 Главное меню", "menu:main"]]
  ]);

export const hourlyKeyboard = () =>
  kb([
    [["➕ Да, добавить план", "task:add"], ["✅ Нет, всё под контролем", "hourly:ok"]],
    [["📋 Показать задачи", "tasks:list"]]
  ]);

export const taskActionKeyboard = (taskId: number) =>
  kb([
    [["✅ Выполнено", `task:complete:${taskId}`], ["🔁 Перенести", `task:postpone:${taskId}`], ["❌ Отменить", `task:cancel:${taskId}`]],
    [["🏠 Главное меню", "menu:main"]]
  ]);

export const backMainKeyboard = () => kb([[["🏠 Главное меню", "menu:main"]]]);
