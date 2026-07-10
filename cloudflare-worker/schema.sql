CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  telegram_id TEXT UNIQUE NOT NULL,
  username TEXT,
  first_name TEXT,
  timezone TEXT DEFAULT 'Asia/Tashkent',
  active_menu_chat_id TEXT,
  active_menu_message_id INTEGER,
  active_window_version INTEGER DEFAULT 0,
  state TEXT,
  state_payload TEXT,
  temporary_media_message_id INTEGER,
  created_at TEXT,
  updated_at TEXT
);

CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  title TEXT NOT NULL,
  description TEXT,
  category TEXT,
  priority TEXT,
  status TEXT,
  estimated_minutes INTEGER,
  deadline_at TEXT,
  reminder_at TEXT,
  completed_at TEXT,
  completion_comment TEXT,
  fail_reason TEXT,
  postponed_count INTEGER DEFAULT 0,
  created_at TEXT,
  updated_at TEXT
);

CREATE TABLE IF NOT EXISTS task_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id INTEGER NOT NULL,
  event_type TEXT NOT NULL,
  old_value TEXT,
  new_value TEXT,
  comment TEXT,
  created_at TEXT
);

CREATE TABLE IF NOT EXISTS reminder_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  reminder_type TEXT NOT NULL,
  sent_at TEXT,
  unique_key TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS plan_check_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  hour_key TEXT NOT NULL,
  response TEXT,
  sent_at TEXT,
  UNIQUE(user_id, hour_key)
);

CREATE INDEX IF NOT EXISTS idx_tasks_user_status ON tasks(user_id, status);
CREATE INDEX IF NOT EXISTS idx_tasks_deadline_at ON tasks(deadline_at);
CREATE INDEX IF NOT EXISTS idx_tasks_reminder_at ON tasks(reminder_at);
CREATE INDEX IF NOT EXISTS idx_reminder_logs_unique_key ON reminder_logs(unique_key);
CREATE INDEX IF NOT EXISTS idx_plan_check_logs_user_hour ON plan_check_logs(user_id, hour_key);
