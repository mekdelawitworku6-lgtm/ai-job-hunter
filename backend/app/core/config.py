"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for API, database, workers, and integrations."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Job Hunter"
    app_env: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # Security
    secret_key: str = "change-me-to-a-long-random-secret"
    access_token_expire_minutes: int = 60
    algorithm: str = "HS256"

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/ai_job_hunter"
    database_url_sync: str = "postgresql+psycopg://postgres:postgres@localhost:5432/ai_job_hunter"

    # Private storage
    cv_storage_dir: str = "./cv_storage"
    telegram_session_dir: str = "./sessions"

    # Telegram
    telegram_api_id: str = ""
    telegram_api_hash: str = ""
    telegram_session_name: str = "ai_job_hunter"
    telegram_bot_token: str = ""

    # AI provider
    anthropic_api_key: str = ""
    ai_model: str = "claude-sonnet-4-5"
    daily_ai_limit_per_user: int = 20


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


settings = get_settings()
