import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import BaseModel


load_dotenv()


class Settings(BaseModel):
    bot_token: str
    webhook_base_url: str
    webhook_secret: str
    database_url: str
    timezone: str = "Asia/Tashkent"

    @property
    def webhook_url(self) -> str:
        return f"{self.webhook_base_url.rstrip('/')}/webhook"


@lru_cache
def get_settings() -> Settings:
    return Settings(
        bot_token=os.getenv("BOT_TOKEN", ""),
        webhook_base_url=os.getenv("WEBHOOK_BASE_URL", ""),
        webhook_secret=os.getenv("WEBHOOK_SECRET", ""),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./data/dev.db"),
        timezone=os.getenv("TIMEZONE", "Asia/Tashkent"),
    )
