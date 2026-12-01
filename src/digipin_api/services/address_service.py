"""Use cases that combine the parser, a geocoder and the DIGIPIN conversion."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass

from digipin_api.core import digipin
from digipin_api.core.address import ParsedAddress, PinInfo, parse_with_lookup
from digipin_api.core.address.reference import norm
from digipin_api.core.errors import AddressNotFound, CoordinatesOutOfBounds
from digipin_api.providers.base import GeocodeCandidate, Geocoder, ReverseResult
from digipin_api.services.digipin_service import Point, decode_point, encode_point


def parse(text: str) -> ParsedAddress:
    return parse_with_lookup(text)


@dataclass(frozen=True)
class GeocodeInfo:
    query: str
    match_level: str  # street, locality, city or pincode: how much of the address matched
    display_name: str
    importance: float | None
    candidates: int
    source: str = "geocoder"  # geocoder, or pincode_centroid when the map found nothing usable
    area_prefix: str | None = None  # DIGIPIN prefix of the PIN code area, when it is known
    inside_pin_area: bool | None = None  # True: the point was checked against the PIN area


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
        parts: list[str] = []
        for n in names:
            if (v := parsed.value(n)) and norm(v) not in {norm(p) for p in parts}:
                parts.append(v)  # "Lucknow, Lucknow" is searched as "Lucknow"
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


@dataclass(frozen=True)
class PinArea:
    """The ground a PIN code covers: a DIGIPIN prefix and a circle, from the post offices."""

    prefix: str
    latitude: float
    longitude: float
    radius_km: float
    coarse: bool  # the centre is the district's, so the circle is wide

    def contains(self, latitude: float, longitude: float) -> bool:
        limit = self.radius_km * (1.2 if self.coarse else 1.5) + 3.0
        if _distance_km(self.latitude, self.longitude, latitude, longitude) > limit:
            return False
        try:
            return digipin.encode(latitude, longitude).startswith(self.prefix)
        except CoordinatesOutOfBounds:
            return False


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 6371 * 2 * math.asin(math.sqrt(a))


def pin_area(info: PinInfo | None) -> PinArea | None:
    """DIGIPIN prefix shared by the centre and the four edges of the PIN circle."""
    if not info or info.lat is None or info.lon is None or info.radius_km is None:
        return None
    dlat = info.radius_km / 111.195
    dlon = info.radius_km / (111.195 * max(math.cos(math.radians(info.lat)), 0.2))
    spots = [
        (info.lat, info.lon),
        (info.lat + dlat, info.lon),
        (info.lat - dlat, info.lon),
        (info.lat, info.lon + dlon),
        (info.lat, info.lon - dlon),
    ]
    try:
        codes = [digipin.encode(lat, lon) for lat, lon in spots]
    except CoordinatesOutOfBounds:
        return None
    prefix = os.path.commonprefix(codes)  # the longest start that all five codes share
    return PinArea(prefix, info.lat, info.lon, info.radius_km, info.coarse)


def resolve_address(text: str, geocoder: Geocoder) -> Resolved:
    """Address text to coordinates and DIGIPIN, narrowing step by step.

    The PIN code gives the area first (a DIGIPIN prefix). The street, locality and city searches
    run from most to least specific, and a result only counts if it lies inside that area, so
    "Electronic City" in Goa is not accepted for a Bengaluru PIN code. If nothing inside the
    area is found, the middle of the PIN code area is returned, labelled as such.
    """
    parsed = parse_with_lookup(text)
    area = pin_area(parsed.pin_info if isinstance(parsed.pin_info, PinInfo) else None)
    queries = _queries(parsed)
    if not queries and not area:
        raise AddressNotFound(
            "the address has no place information (street, locality, city, state or PIN code)"
        )
    for level, query, parts in queries:
        candidates = geocoder.geocode(query)
        if area:
            candidates = [c for c in candidates if area.contains(c.latitude, c.longitude)]
        if candidates:
            ranked = _ranked(candidates)
            best = ranked[0]
            info = GeocodeInfo(
                query,
                level,
                best.display_name,
                best.importance,
                len(candidates),
                "geocoder",
                area.prefix if area else None,
                True if area else None,
            )
            point = encode_point(best.latitude, best.longitude)
            return Resolved(parsed, point, info, _clarification(parsed, level, parts, ranked))
    if area:
        pin = parsed.value("pincode")
        place = ", ".join(p for p in (parsed.value("district"), parsed.value("state")) if p)
        info = GeocodeInfo(
            pin or "", "pincode", f"PIN {pin} area, {place}", None, 0, "pincode_centroid",
            area.prefix, True,
        )  # fmt: skip
        reasons = [
            f"The map found nothing inside the area of PIN code {pin}, "
            "so this is the middle of that PIN code area, not the address."
        ]
        unmatched = [v for n in ("street", "locality") if (v := parsed.value(n))]
        if unmatched:
            reasons.append("The map does not know: " + ", ".join(unmatched) + ".")
        return Resolved(
            parsed,
            encode_point(area.latitude, area.longitude),
            info,
            Clarification(True, reasons, unmatched, []),
        )
    raise AddressNotFound("no location was found for this address")


def reverse_digipin(code: str, geocoder: Geocoder) -> Reversed:
    """DIGIPIN to the nearest known address. The address is a hint, not a guarantee."""
    point = decode_point(code)
    address = geocoder.reverse(point.latitude, point.longitude)
    if address is None:
        raise AddressNotFound("no address was found near this DIGIPIN")
    return Reversed(point, address)
