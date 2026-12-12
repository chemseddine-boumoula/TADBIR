"""Application configuration using pydantic-settings."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the TADBIR backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="TADBIR_",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "TADBIR Backend"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = False
    log_level: str = "INFO"

    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./tadbir.db"
    cors_origins: list[str] = ["*"]

    max_csv_size_bytes: int = 10 * 1024 * 1024
    csv_upload_dir: str = "./data/uploads"
    ai_enabled: bool = False
    auto_seed_demo: bool = True
    ai_adapter: str = "baseline"  # "baseline" or "mizan"
    mizan_forecast_csv: str = "./data/mizan/wilaya_timeline_forecast_ordered.csv"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
