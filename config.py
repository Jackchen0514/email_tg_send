from typing import List
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Resend
    RESEND_API_KEY: str
    RESEND_WEBHOOK_SECRET: str = ""  # whsec_... from Resend dashboard

    # Telegram
    TG_BOT_TOKEN: str
    TG_CHAT_IDS: List[str] = []

    @field_validator("TG_CHAT_IDS", mode="before")
    @classmethod
    def parse_chat_ids(cls, v):
        if isinstance(v, (int, float)):
            return [str(int(v))]
        if isinstance(v, str):
            return [x.strip() for x in v.split(",") if x.strip()]
        return v


settings = Settings()
