from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    PROJECT_NAME: str = "PyMastery API"
    API_PREFIX: str = "/api"
    DEBUG: bool = True
    SQL_ECHO: bool = False

    DATABASE_URL: str = "postgresql+asyncpg://pymastery:pymastery@db:5432/pymastery"
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str | None = None
    CELERY_RESULT_BACKEND: str | None = None
    CELERY_TASK_TIMEOUT_SECONDS: int = 60
    CELERY_AI_TIMEOUT_SECONDS: int = 60
    CELERY_TIMEZONE: str = "Europe/Moscow"
    DAILY_TASK_LOCK_TTL_SECONDS: int = 120
    GIGACHAT_CREDENTIALS: str | None = None
    GIGACHAT_MODEL: str = "GigaChat"
    GIGACHAT_TEMPERATURE: float = 0.2
    GIGACHAT_TIMEOUT_SECONDS: int = 60
    GIGACHAT_VERIFY_SSL: bool = False

    SECRET_KEY: str = "super-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:3000"]
    ADMIN_EMAILS: str = "demo@example.com"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
