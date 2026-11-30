from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class MapLinks:
    """Strings that open a point in a map."""

    coordinates: str  # "lat,lng", pastes into most map search boxes
    geo_uri: str  # geo:lat,lng, opens the map app on phones
    google_maps_url: str
    openstreetmap_url: str


@dataclass(frozen=True)
class Bounds:
    min_latitude: float
    max_latitude: float
    min_longitude: float
    max_longitude: float


@dataclass(frozen=True)
class Coordinates:
    """A DIGIPIN and the point it stands for (the cell centre when decoded)."""

    digipin: str  # 10 characters, no separators
    formatted: str  # for example 39J-49L-L8T4
    latitude: float
    longitude: float
    bounds: Bounds  # the cell, about 3.8 m x 3.8 m
    map: MapLinks


@dataclass(frozen=True)
class ParsedField:
    value: str
    confidence: float  # 0 to 1


@dataclass(frozen=True)
class ParsedAddress:
    """Address fields found in the text. Missing fields are absent from `fields`."""

    fields: Dict[str, ParsedField] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    def get(self, name: str) -> Optional[str]:
        found = self.fields.get(name)
        return found.value if found else None


@dataclass(frozen=True)
class AddressResult(Coordinates):
    parsed: ParsedAddress = field(default_factory=ParsedAddress)
    match_level: str = ""  # street, locality, city or pincode: how much of the address matched
    query: str = ""  # what was sent to the map search
    found_as: str = ""  # the map's name for the place it found
    candidates: int = 0

    @property
    def is_approximate(self) -> bool:
        """True when only the city or PIN code area was found, not the street or locality."""
        return self.match_level in ("city", "pincode")


@dataclass(frozen=True)
class ReverseResult(Coordinates):
    address: str = ""  # nearest known address, a hint and not a guarantee
    address_components: Dict[str, Any] = field(default_factory=dict)
