"""Settings read once from environment variables (and a local .env file)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    geocoder_provider: str = "nominatim"  # nominatim or google
    google_maps_api_key: str = ""

    nominatim_base_url: str = "https://nominatim.openstreetmap.org"
    nominatim_user_agent: str = "sher-lockin/0.1"
    nominatim_timeout_seconds: float = 10.0
    geocoder_cache_size: int = 2048
    geocoder_cache_ttl_seconds: float = 86400.0

    database_url: str = ""  # Postgres URL for saved places. Empty turns the feature off.

    feedback_poll_minutes: int = Field(default=360, ge=1)  # how often stored feedback is processed
    feedback_retention_days: int = Field(default=180, ge=0)  # 0 keeps until the owner deletes
    place_retention_days: int = Field(default=0, ge=0)  # 0 keeps until the owner deletes
    note_retention_days: int = Field(default=0, ge=0)  # 0 keeps until the contributor deletes

    api_keys: str = ""  # name:sha256_of_key[:requests_per_minute], comma separated
    default_rate_limit_per_minute: int = Field(default=60, ge=1)
    cors_origins: str = ""
    log_level: str = "INFO"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
