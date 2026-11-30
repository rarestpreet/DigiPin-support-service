"""Settings read once from environment variables (and a local .env file)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    nominatim_base_url: str = "https://nominatim.openstreetmap.org"
    nominatim_user_agent: str = "digipin-address-service/0.1"
    nominatim_timeout_seconds: float = 10.0
    geocoder_cache_size: int = 2048
    geocoder_cache_ttl_seconds: float = 86400.0

    api_keys: str = ""  # name:sha256_of_key[:requests_per_minute], comma separated
    default_rate_limit_per_minute: int = Field(default=60, ge=1)
    cors_origins: str = ""
    log_level: str = "INFO"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
