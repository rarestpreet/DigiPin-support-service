"""Geocoder interface. The service depends on this, never on a specific provider."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class GeoBox:
    """A latitude and longitude rectangle that a search should stay inside."""

    min_lat: float
    max_lat: float
    min_lon: float
    max_lon: float

    def contains(self, lat: float, lon: float) -> bool:
        return self.min_lat <= lat <= self.max_lat and self.min_lon <= lon <= self.max_lon


@dataclass(frozen=True)
class GeocodeCandidate:
    latitude: float
    longitude: float
    display_name: str
    importance: float | None = None
    components: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ReverseResult:
    display_name: str
    components: dict[str, str] = field(default_factory=dict)


class Geocoder(Protocol):
    def geocode(self, query: str, bounds: GeoBox | None = None) -> list[GeocodeCandidate]:
        """Candidates for a free-text place query, best first. Empty list if nothing matches.

        With `bounds`, only places inside the box are wanted. Providers that can only bias
        towards a box (Google) may still return outside it, so the caller checks again."""

    def reverse(self, latitude: float, longitude: float) -> ReverseResult | None:
        """Nearest address for a point, or None if there is nothing nearby."""
