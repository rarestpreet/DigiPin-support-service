"""Use cases that combine the parser, a geocoder and the DIGIPIN conversion."""

from __future__ import annotations

from dataclasses import dataclass

from digipin_api.core.address import ParsedAddress, parse_address
from digipin_api.core.errors import AddressNotFound
from digipin_api.providers.base import GeocodeCandidate, Geocoder, ReverseResult
from digipin_api.services.digipin_service import Point, decode_point, encode_point


def parse(text: str) -> ParsedAddress:
    return parse_address(text)


@dataclass(frozen=True)
class GeocodeInfo:
    query: str
    match_level: str  # street, locality, city or pincode: how much of the address matched
    display_name: str
    importance: float | None
    candidates: int


@dataclass(frozen=True)
class Resolved:
    parsed: ParsedAddress
    point: Point
    geocode: GeocodeInfo


@dataclass(frozen=True)
class Reversed:
    point: Point
    address: ReverseResult


def _queries(parsed: ParsedAddress) -> list[tuple[str, str]]:
    """(match_level, query) from most to least specific, without repeats."""
    value = parsed.value
    tiers = [
        (
            "street",
            [value("street"), value("locality"), value("city"), value("state"), value("pincode")],
        ),
        ("locality", [value("locality"), value("city"), value("state"), value("pincode")]),
        ("city", [value("city"), value("district"), value("state")]),
        ("pincode", [value("pincode"), "India"] if value("pincode") else []),
    ]
    queries: list[tuple[str, str]] = []
    seen: set[str] = set()
    for level, parts in tiers:
        query = ", ".join(p for p in parts if p)
        if query and query not in seen and query != "India":
            seen.add(query)
            queries.append((level, query))
    return queries


def _best(candidates: list[GeocodeCandidate]) -> GeocodeCandidate:
    return max(candidates, key=lambda c: c.importance if c.importance is not None else -1.0)


def resolve_address(text: str, geocoder: Geocoder) -> Resolved:
    """Address text to coordinates and DIGIPIN. Tries the full address, then less detail."""
    parsed = parse_address(text)
    queries = _queries(parsed)
    if not queries:
        raise AddressNotFound(
            "the address has no place information (street, locality, city, state or PIN code)"
        )
    for level, query in queries:
        candidates = geocoder.geocode(query)
        if candidates:
            best = _best(candidates)
            info = GeocodeInfo(query, level, best.display_name, best.importance, len(candidates))
            return Resolved(parsed, encode_point(best.latitude, best.longitude), info)
    raise AddressNotFound("no location was found for this address")


def reverse_digipin(code: str, geocoder: Geocoder) -> Reversed:
    """DIGIPIN to the nearest known address. The address is a hint, not a guarantee."""
    point = decode_point(code)
    address = geocoder.reverse(point.latitude, point.longitude)
    if address is None:
        raise AddressNotFound("no address was found near this DIGIPIN")
    return Reversed(point, address)
