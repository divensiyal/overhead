"""Runtime settings, read from environment variables (or a local .env file)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_db_url(url: str) -> str:
    """Accept the plain postgres:// URL Supabase shows and select the psycopg 3 driver."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres@localhost:5432/overhead"
    celestrak_base_url: str = "https://celestrak.org"
    user_agent: str = "Overhead/1.0 (+https://github.com/divensiyal/overhead)"
    # Comma-separated list, or "*" for any origin (the API is public and read-only).
    cors_origins: str = "*"
    # How often the API re-checks the database for a newer refresh.
    cache_ttl_s: int = 300
    # Cap for the "bright satellites tonight" search window.
    max_visible_window_h: int = 48

    @property
    def sqlalchemy_url(self) -> str:
        return normalize_db_url(self.database_url)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
