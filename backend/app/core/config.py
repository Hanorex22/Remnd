"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Centralized server configuration. Never hardcode secrets."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    LIFEOS_ENV: str = "development"
    LIFEOS_APP_NAME: str = "LifeOS"
    LIFEOS_SECRET_KEY: str = "dev-insecure-change-me-in-production-64-chars-minimum"
    LIFEOS_CORS_ORIGINS: str = (
        "http://localhost:3000,http://127.0.0.1:3000,capacitor://localhost,http://localhost"
    )
    LIFEOS_UPLOAD_DIR: str = str(BASE_DIR / "uploads")
    LIFEOS_MAX_UPLOAD_MB: int = 25

    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'lifeos.db').as_posix()}"

    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    AI_PROVIDER: str = "local_heuristic"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"

    VAPID_PUBLIC_KEY: str = ""
    VAPID_PRIVATE_KEY: str = ""
    VAPID_CLAIM_EMAIL: str = "mailto:notifications@lifeos.local"

    FIREBASE_CREDENTIALS_PATH: str = ""
    FIREBASE_PROJECT_ID: str = ""

    SCHEDULER_ENABLED: bool = True
    SCHEDULER_POLL_SECONDS: int = 15

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.LIFEOS_CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
