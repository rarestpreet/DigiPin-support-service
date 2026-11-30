"""Application factory. Run with: uvicorn digipin_api.main:create_app --factory"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from digipin_api import __version__
from digipin_api.api.errors import register_error_handlers
from digipin_api.api.middleware import register_middleware
from digipin_api.api.routes import protected, public
from digipin_api.api.security import ApiKeyGuard, parse_api_keys
from digipin_api.config import Settings, get_settings
from digipin_api.logging_config import configure_logging
from digipin_api.providers.base import Geocoder
from digipin_api.providers.nominatim import NominatimGeocoder

logger = logging.getLogger("digipin_api")
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


def create_app(geocoder: Geocoder | None = None, settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="DIGIPIN Address Service",
        version=__version__,
        description=(
            "Parse Indian addresses, find their location, and convert between coordinates and "
            "DIGIPIN, India Post's 10-character grid code."
        ),
    )
    keys = parse_api_keys(settings.api_keys, settings.default_rate_limit_per_minute)
    app.state.guard = ApiKeyGuard(keys)
    app.state.geocoder = geocoder or NominatimGeocoder(
        base_url=settings.nominatim_base_url,
        user_agent=settings.nominatim_user_agent,
        timeout=settings.nominatim_timeout_seconds,
        cache_size=settings.geocoder_cache_size,
        cache_ttl=settings.geocoder_cache_ttl_seconds,
    )
    if not keys:
        logger.warning("API_KEYS is empty: authentication is disabled (local development only)")

    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type", "X-API-Key"],
            expose_headers=["X-Trace-Id", "X-RateLimit-Limit", "X-RateLimit-Remaining"],
        )
    register_middleware(app)
    register_error_handlers(app)
    app.include_router(public)
    app.include_router(protected)
    if FRONTEND_DIR.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
    return app
