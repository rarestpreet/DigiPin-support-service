"""Deterministic geocoder for tests and offline development."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field

from lockin_api.core.address.reference import norm
from lockin_api.providers.base import GeoBox, GeocodeCandidate, ReverseResult


@dataclass(frozen=True)
class MockPlace:
    query: str  # the exact (normalised) query text this place is found by
    latitude: float
    longitude: float
    display_name: str
    components: dict[str, str] = field(default_factory=dict)


def _distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 6_371_000 * 2 * math.asin(math.sqrt(a))


class MockGeocoder:
    def __init__(self, places: Iterable[MockPlace], reverse_radius_m: float = 5000) -> None:
        self._places = sorted(places, key=lambda p: len(norm(p.query)), reverse=True)
        self._radius = reverse_radius_m
        self.queries: list[str] = []  # every geocode query received, for assertions
        self.bounds: list[GeoBox | None] = []  # the box sent with each query

    def geocode(self, query: str, bounds: GeoBox | None = None) -> list[GeocodeCandidate]:
        self.queries.append(query)
        self.bounds.append(bounds)
        key = norm(query)
        return [
            GeocodeCandidate(p.latitude, p.longitude, p.display_name, 1.0, dict(p.components))
            for p in self._places
            if norm(p.query) == key and (bounds is None or bounds.contains(p.latitude, p.longitude))
        ]

    def reverse(self, latitude: float, longitude: float) -> ReverseResult | None:
        best = min(
            self._places,
            key=lambda p: _distance_m(latitude, longitude, p.latitude, p.longitude),
            default=None,
        )
        if best and _distance_m(latitude, longitude, best.latitude, best.longitude) <= self._radius:
            return ReverseResult(best.display_name, dict(best.components))
        return None
