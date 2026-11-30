"""HTTP routes. Each handler calls one service function and maps the result to a response."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from digipin_api.core.address import FIELD_NAMES, ParsedAddress
from digipin_api.core.mapcodes import MapLinks
from digipin_api.providers.base import Geocoder
from digipin_api.schemas.models import (
    AddressHint,
    AddressRequest,
    Bounds,
    DigipinRequest,
    EncodeRequest,
    ErrorOut,
    FieldOut,
    GeocodeOut,
    HealthOut,
    MapLinksOut,
    ParsedOut,
    PointOut,
    ResolveOut,
    ReverseOut,
)
from digipin_api.services import address_service, digipin_service
from digipin_api.services.digipin_service import Point

ERRORS = {422: {"model": ErrorOut}, 401: {"model": ErrorOut}, 429: {"model": ErrorOut}}


def require_key(request: Request) -> None:
    request.app.state.guard(request)


def get_geocoder(request: Request) -> Geocoder:
    return request.app.state.geocoder


def _map(links: MapLinks) -> MapLinksOut:
    return MapLinksOut(**vars(links))


def _point(point: Point) -> dict:
    cell = point.cell
    return {
        "digipin": point.digipin,
        "formatted": point.formatted,
        "latitude": point.latitude,
        "longitude": point.longitude,
        "bounds": Bounds(
            min_latitude=cell.min_lat,
            max_latitude=cell.max_lat,
            min_longitude=cell.min_lon,
            max_longitude=cell.max_lon,
        ),
        "map": _map(point.map),
    }


def _parsed(parsed: ParsedAddress) -> ParsedOut:
    fields = {
        name: FieldOut(value=f.value, confidence=f.confidence)
        for name in FIELD_NAMES
        if (f := parsed.fields[name])
    }
    return ParsedOut(**fields, warnings=parsed.warnings)


public = APIRouter(prefix="/api/v1", tags=["service"])
protected = APIRouter(prefix="/api/v1", dependencies=[Depends(require_key)], responses=ERRORS)


@public.get("/health", response_model=HealthOut)
def health(request: Request) -> HealthOut:
    return HealthOut(status="ok", auth_required=request.app.state.guard.enabled)


@protected.post("/digipin/encode", response_model=PointOut, tags=["digipin"])
def encode(body: EncodeRequest) -> dict:
    """Coordinates to DIGIPIN, with the cell bounds and map links."""
    return _point(digipin_service.encode_point(body.latitude, body.longitude))


@protected.post("/digipin/decode", response_model=PointOut, tags=["digipin"])
def decode(body: DigipinRequest) -> dict:
    """DIGIPIN to the centre of its cell, with the cell bounds and map links."""
    return _point(digipin_service.decode_point(body.digipin))


@protected.post("/address/parse", response_model=ParsedOut, tags=["address"])
def parse(body: AddressRequest) -> ParsedOut:
    """Split a free-text Indian address into fields. No network call."""
    return _parsed(address_service.parse(body.address))


@protected.post("/address/resolve", response_model=ResolveOut, tags=["address"])
def resolve(body: AddressRequest, geocoder: Annotated[Geocoder, Depends(get_geocoder)]) -> dict:
    """Address text to coordinates and DIGIPIN."""
    result = address_service.resolve_address(body.address, geocoder)
    info = result.geocode
    return {
        **_point(result.point),
        "parsed": _parsed(result.parsed),
        "geocode": GeocodeOut(
            query=info.query,
            match_level=info.match_level,
            display_name=info.display_name,
            importance=info.importance,
            candidates=info.candidates,
        ),
    }


@protected.post("/address/reverse", response_model=ReverseOut, tags=["address"])
def reverse(body: DigipinRequest, geocoder: Annotated[Geocoder, Depends(get_geocoder)]) -> dict:
    """DIGIPIN to the nearest known address. The address is a hint, not a guarantee."""
    result = address_service.reverse_digipin(body.digipin, geocoder)
    return {
        **_point(result.point),
        "address": AddressHint(
            display_name=result.address.display_name, components=result.address.components
        ),
    }
