"""Use cases that combine the parser, a geocoder and the DIGIPIN conversion."""

from __future__ import annotations

from dataclasses import dataclass

from digipin_api.core.address import ParsedAddress, parse_address
from digipin_api.core.errors import AddressNotFound, CoordinatesOutOfBounds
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
class Alternative:
    """Another place the geocoder found for the same query."""

    display_name: str
    importance: float | None
    point: Point


@dataclass(frozen=True)
class Clarification:
    """Whether a person should confirm the location, and what to show them."""

    needed: bool
    reasons: list[str]
    unmatched: list[str]  # parts of the address the map did not know
    alternatives: list[Alternative]  # other candidates, best first, empty when not needed


@dataclass(frozen=True)
class Resolved:
    parsed: ParsedAddress
    point: Point
    geocode: GeocodeInfo
    clarification: Clarification


@dataclass(frozen=True)
class Reversed:
    point: Point
    address: ReverseResult


# Which parsed fields each tier searches with. A tier is skipped when its own field is missing,
# so "street" always means that a street was actually part of the query.
_TIERS: list[tuple[str, str | None, list[str]]] = [
    ("street", "street", ["street", "locality", "city", "state", "pincode"]),
    ("locality", "locality", ["locality", "city", "state", "pincode"]),
    ("city", None, ["city", "district", "state"]),
    ("pincode", "pincode", ["pincode"]),
]


def _queries(parsed: ParsedAddress) -> list[tuple[str, str, list[str]]]:
    """(match_level, query, parts), most to least specific, without repeats."""
    queries: list[tuple[str, str, list[str]]] = []
    seen: set[str] = set()
    for level, required, names in _TIERS:
        if required and not parsed.value(required):
            continue
        parts = [v for n in names if (v := parsed.value(n))]
        if level == "pincode":
            parts.append("India")
        query = ", ".join(parts)
        if query and query not in seen and query != "India":
            seen.add(query)
            queries.append((level, query, parts))
    return queries


def _ranked(candidates: list[GeocodeCandidate]) -> list[GeocodeCandidate]:
    return sorted(
        candidates, key=lambda c: c.importance if c.importance is not None else -1.0, reverse=True
    )


_REASONS = {
    "city": "Only the city was found, so the point is the middle of the city, not the address.",
    "pincode": "Only the PIN code area was found, so the point is approximate.",
}


def _clarification(
    parsed: ParsedAddress, level: str, parts: list[str], ranked: list[GeocodeCandidate]
) -> Clarification:
    searched = " ".join(parts).lower()
    unmatched = [
        v
        for name in ("street", "locality")
        if (v := parsed.value(name)) and v.lower() not in searched
    ]
    reasons = []
    if level in _REASONS:
        reasons.append(_REASONS[level])
    if unmatched:
        reasons.append("The map does not know: " + ", ".join(unmatched) + ".")
    needed = bool(reasons)
    alternatives: list[Alternative] = []
    if needed:
        for cand in ranked[:5]:
            try:
                point = encode_point(cand.latitude, cand.longitude)
            except CoordinatesOutOfBounds:
                continue
            alternatives.append(Alternative(cand.display_name, cand.importance, point))
    return Clarification(needed, reasons, unmatched, alternatives)


def resolve_address(text: str, geocoder: Geocoder) -> Resolved:
    """Address text to coordinates and DIGIPIN. Tries the full address, then less detail."""
    parsed = parse_address(text)
    queries = _queries(parsed)
    if not queries:
        raise AddressNotFound(
            "the address has no place information (street, locality, city, state or PIN code)"
        )
    for level, query, parts in queries:
        candidates = geocoder.geocode(query)
        if candidates:
            ranked = _ranked(candidates)
            best = ranked[0]
            info = GeocodeInfo(query, level, best.display_name, best.importance, len(candidates))
            point = encode_point(best.latitude, best.longitude)
            return Resolved(parsed, point, info, _clarification(parsed, level, parts, ranked))
    raise AddressNotFound("no location was found for this address")


def reverse_digipin(code: str, geocoder: Geocoder) -> Reversed:
    """DIGIPIN to the nearest known address. The address is a hint, not a guarantee."""
    point = decode_point(code)
    address = geocoder.reverse(point.latitude, point.longitude)
    if address is None:
        raise AddressNotFound("no address was found near this DIGIPIN")
    return Reversed(point, address)
