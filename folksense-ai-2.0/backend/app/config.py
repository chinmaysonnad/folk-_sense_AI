"""Application settings (environment driven, with safe demo defaults)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "FolkSense AI 2.0"
    database_url: str = ""
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Weather (Open-Meteo, no key required)
    open_meteo_forecast_url: str = "https://api.open-meteo.com/v1/forecast"
    open_meteo_ensemble_url: str = "https://ensemble-api.open-meteo.com/v1/ensemble"
    open_meteo_archive_url: str = "https://archive-api.open-meteo.com/v1/archive"
    open_meteo_ensemble_model: str = "ecmwf_ifs025"
    weather_timeout_seconds: float = 12.0
    weather_cache_minutes: int = 30

    # AI interpretation
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    # Speech to text
    speech_provider: str = ""
    openai_api_key: str = ""
    openai_transcribe_model: str = "whisper-1"

    # Accounts: email verification and password reset
    public_app_url: str = "http://localhost:3000"
    email_from: str = "FolkSense AI <no-reply@folksense.local>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = True
    # Local development only: return the link instead of emailing it when the
    # console mail mode is active. Set 0 on a shared deployment.
    expose_auth_links: bool = True

    # Storage
    storage_dir: str = "./storage/audio"
    audio_draft_retention_hours: int = 24

    # Worker
    worker_enabled: bool = True
    evaluation_interval_minutes: int = 5
    alert_interval_minutes: int = 10

    # Data
    auto_seed: bool = True
    min_sample_for_support: int = 10
    demo_observation_count: int = 64

    # Manual worker triggers (/api/admin/*). Useful locally, off in production.
    admin_actions_enabled: bool = True

    @property
    def sqlalchemy_url(self) -> str:
        url = (self.database_url or "").strip()
        if not url:
            return f"sqlite:///{BASE_DIR / 'folksense.db'}"
        # Accept bare postgres URLs from Supabase dashboards.
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    @property
    def is_postgres(self) -> bool:
        return self.sqlalchemy_url.startswith("postgresql")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def audio_dir(self) -> Path:
        p = Path(self.storage_dir)
        if not p.is_absolute():
            p = BASE_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def ai_provider(self) -> str:
        return "gemini" if self.gemini_api_key else "rules"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
