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
class Alternative:
    """Another place found for the same address search."""

    display_name: str
    digipin: str
    latitude: float
    longitude: float
    map: MapLinks
    importance: Optional[float] = None


@dataclass(frozen=True)
class Clarification:
    """Whether a person should confirm the location before it is used."""

    needed: bool = False
    reasons: List[str] = field(default_factory=list)  # plain language, safe to show
    unmatched: List[str] = field(default_factory=list)  # parts the map did not know
    alternatives: List[Alternative] = field(default_factory=list)


@dataclass(frozen=True)
class Area:
    """The square named by a DIGIPIN prefix."""

    prefix: str
    level: int
    bounds: Bounds
    center_latitude: float
    center_longitude: float
    height_m: float
    width_m: float
    map: MapLinks


@dataclass(frozen=True)
class Comparison:
    first: Coordinates
    second: Coordinates
    common_prefix: str
    common_length: int
    distance_m: float


@dataclass(frozen=True)
class AddressResult(Coordinates):
    parsed: ParsedAddress = field(default_factory=ParsedAddress)
    match_level: str = ""  # street, locality, city or pincode: how much of the address matched
    query: str = ""  # what was sent to the map search
    found_as: str = ""  # the map's name for the place it found
    candidates: int = 0
    clarification: Clarification = field(default_factory=Clarification)
    source: str = "geocoder"  # geocoder, or pincode_centroid when only the PIN area centre is known
    area_prefix: Optional[str] = None  # DIGIPIN prefix of the PIN code area, when the PIN is known
    inside_pin_area: Optional[bool] = None  # True when the point was checked against that area
    confirmed: List[str] = field(
        default_factory=list
    )  # state, district, city, pincode it agreed with
    formatted_address: Optional[str] = None  # the street and locality part, with commas
    normalized_address: Optional[str] = None  # all fields in one standard order

    @property
    def needs_clarification(self) -> bool:
        """True when a person should confirm the location (see `clarification.reasons`)."""
        return self.clarification.needed

    @property
    def is_approximate(self) -> bool:
        """True when only the city or PIN code area was found, not the street or locality."""
        return self.match_level in ("city", "pincode")


@dataclass(frozen=True)
class ReverseResult(Coordinates):
    address: str = ""  # nearest known address, a hint and not a guarantee
    address_components: Dict[str, Any] = field(default_factory=dict)
