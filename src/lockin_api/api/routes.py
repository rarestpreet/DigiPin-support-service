"""HTTP routes. Each handler calls one service function and maps the result to a response."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from lockin_api.core.address import FIELD_NAMES, ParsedAddress, normalized_address
from lockin_api.core.mapcodes import MapLinks
from lockin_api.providers.base import Geocoder
from lockin_api.schemas.models import (
    AddressHint,
    AddressRequest,
    AlternativeOut,
    AreaOut,
    Bounds,
    ClarificationOut,
    CompareOut,
    CompareRequest,
    DigipinRequest,
    EncodeRequest,
    ErrorOut,
    FieldOut,
    GeocodeOut,
    HealthOut,
    MapLinksOut,
    ParsedOut,
    PointOut,
    PrefixRequest,
    ResolveOut,
    ReverseOut,
)
from lockin_api.services import address_service, digipin_service
from lockin_api.services.digipin_service import Point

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
        name: FieldOut(value=f.value, confidence=f.confidence, source=f.source)
        for name in FIELD_NAMES
        if (f := parsed.fields[name])
    }
    return ParsedOut(
        **fields,
        warnings=parsed.warnings,
        formatted=parsed.formatted,
        normalized=normalized_address(parsed),
    )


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


@protected.post("/digipin/prefix", response_model=AreaOut, tags=["digipin"])
def prefix(body: PrefixRequest) -> AreaOut:
    """The square named by the first characters of a DIGIPIN, with its bounds and size.

    A shorter prefix is a bigger square, so this finds the neighbourhood around a code.
    """
    area = digipin_service.prefix_area(body.digipin, body.level)
    cell = area.cell
    return AreaOut(
        prefix=area.prefix,
        level=area.level,
        bounds=Bounds(
            min_latitude=cell.min_lat,
            max_latitude=cell.max_lat,
            min_longitude=cell.min_lon,
            max_longitude=cell.max_lon,
        ),
        center_latitude=cell.center_lat,
        center_longitude=cell.center_lon,
        height_m=round(area.height_m, 1),
        width_m=round(area.width_m, 1),
        map=_map(area.map),
    )


@protected.post("/digipin/compare", response_model=CompareOut, tags=["digipin"])
def compare(body: CompareRequest) -> dict:
    """Shared prefix and distance between two DIGIPINs."""
    result = digipin_service.compare_codes(body.a, body.b)
    return {
        "first": _point(result.first),
        "second": _point(result.second),
        "common_prefix": result.common_prefix,
        "common_length": len(result.common_prefix),
        "distance_m": round(result.distance_m, 1),
    }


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
            source=info.source,
            area_prefix=info.area_prefix,
            inside_pin_area=info.inside_pin_area,
            confirmed=list(info.confirmed),
        ),
        "clarification": ClarificationOut(
            needed=result.clarification.needed,
            reasons=result.clarification.reasons,
            unmatched=result.clarification.unmatched,
            alternatives=[
                AlternativeOut(
                    display_name=alt.display_name,
                    importance=alt.importance,
                    digipin=alt.point.digipin,
                    latitude=alt.point.latitude,
                    longitude=alt.point.longitude,
                    map=_map(alt.point.map),
                )
                for alt in result.clarification.alternatives
            ],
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
