"""Application configuration loaded safely from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings backed by .env."""

    app_name: str = "ShopPrice"
    app_env: str = "development"
    session_secret_key: str = ""
    app_secret_key: str = "change-me-in-production"

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def effective_secret_key(self) -> str:
        """Return SESSION_SECRET_KEY if set, falling back to APP_SECRET_KEY."""
        return self.session_secret_key or self.app_secret_key


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
