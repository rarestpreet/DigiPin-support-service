"""Application factory. Run with: uvicorn lockin_api.main:create_app --factory"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from lockin_api import __version__
from lockin_api.api.errors import register_error_handlers
from lockin_api.api.feedback_routes import feedback, notes
from lockin_api.api.middleware import register_middleware
from lockin_api.api.places_routes import places, shared
from lockin_api.api.routes import protected, public
from lockin_api.api.security import ApiKeyGuard, SlidingWindowLimiter, parse_api_keys
from lockin_api.config import Settings, get_settings
from lockin_api.logging_config import configure_logging
from lockin_api.providers.base import Geocoder
from lockin_api.providers.google import GoogleGeocoder
from lockin_api.providers.nominatim import NominatimGeocoder
from lockin_api.services.feedback_scheduler import FeedbackScheduler
from lockin_api.storage.db import Database

logger = logging.getLogger("lockin_api")
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


def build_geocoder(settings: Settings) -> Geocoder:
    provider = settings.geocoder_provider.strip().lower()
    if provider == "google":
        return GoogleGeocoder(
            api_key=settings.google_maps_api_key,
            timeout=settings.nominatim_timeout_seconds,
            cache_size=settings.geocoder_cache_size,
            cache_ttl=settings.geocoder_cache_ttl_seconds,
        )
    if provider != "nominatim":
        raise ValueError(f"GEOCODER_PROVIDER must be nominatim or google, not {provider!r}")
    return NominatimGeocoder(
        base_url=settings.nominatim_base_url,
        user_agent=settings.nominatim_user_agent,
        timeout=settings.nominatim_timeout_seconds,
        cache_size=settings.geocoder_cache_size,
        cache_ttl=settings.geocoder_cache_ttl_seconds,
    )


def create_app(geocoder: Geocoder | None = None, settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        scheduler = app.state.feedback_scheduler  # only set when DATABASE_URL is
        if scheduler:
            scheduler.start()
        yield
        if scheduler:
            scheduler.stop()

    app = FastAPI(
        lifespan=lifespan,
        title="sher-lockin",
        version=__version__,
        description=(
            "Parse Indian addresses, find their location, and convert between coordinates and "
            "DIGIPIN, India Post's 10-character grid code."
        ),
    )
    keys = parse_api_keys(settings.api_keys, settings.default_rate_limit_per_minute)
    app.state.guard = ApiKeyGuard(keys)
    app.state.geocoder = geocoder or build_geocoder(settings)
    app.state.db = None
    app.state.shared_limiter = SlidingWindowLimiter()
    app.state.geocoder_name = (
        "google"
        if isinstance(app.state.geocoder, GoogleGeocoder)
        else "nominatim"
        if isinstance(app.state.geocoder, NominatimGeocoder)
        else type(app.state.geocoder).__name__.lower()
    )
    app.state.feedback_scheduler = None
    if settings.database_url:
        app.state.db = Database(settings.database_url)
        app.state.db.create_tables()
        app.state.feedback_scheduler = FeedbackScheduler(
            app.state.db,
            app.state.geocoder,
            settings.feedback_poll_minutes,
            settings.feedback_retention_days,
            settings.place_retention_days,
            settings.note_retention_days,
        )
    if not keys:
        logger.warning("API_KEYS is empty: authentication is disabled (local development only)")

    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Content-Type", "X-API-Key", "X-Owner-Ref"],
            expose_headers=["X-Trace-Id", "X-RateLimit-Limit", "X-RateLimit-Remaining"],
        )
    register_middleware(app)
    register_error_handlers(app)
    app.include_router(public)
    app.include_router(protected)
    app.include_router(places)
    app.include_router(feedback)
    app.include_router(notes)
    app.include_router(shared)
    if FRONTEND_DIR.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
    return app
