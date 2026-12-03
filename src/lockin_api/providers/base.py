"""Geocoder interface. The service depends on this, never on a specific provider."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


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
    def geocode(self, query: str) -> list[GeocodeCandidate]:
        """Candidates for a free-text place query, best first. Empty list if nothing matches."""

    def reverse(self, latitude: float, longitude: float) -> ReverseResult | None:
        """Nearest address for a point, or None if there is nothing nearby."""
