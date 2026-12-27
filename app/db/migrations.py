from sqlalchemy import inspect, text

from app.db.database import engine, init_db
from app.db.models import Task


def ensure_user_window_columns() -> None:
    inspector = inspect(engine)
    columns = {column["name"] for column in inspector.get_columns("users")}
    wanted = {
        "active_menu_chat_id": "BIGINT",
        "active_menu_message_id": "INTEGER",
        "active_window_version": "INTEGER DEFAULT 0",
        "temporary_media_message_id": "INTEGER",
        "hourly_prompts": "BOOLEAN NOT NULL DEFAULT FALSE",
    }
    with engine.begin() as connection:
        for column, column_type in wanted.items():
            if column not in columns:
                connection.execute(text(f"ALTER TABLE users ADD COLUMN {column} {column_type}"))


def run_migrations() -> None:
    init_db()
    ensure_user_window_columns()
    for index in Task.__table__.indexes:
        if index.name.startswith("ix_tasks_owner_"):
            index.create(engine, checkfirst=True)
