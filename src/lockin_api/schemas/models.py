"""Request and response models for the HTTP API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from lockin_api.core.address import FIELD_NAMES as _FIELDS


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EncodeRequest(Request):
    latitude: float = Field(examples=[28.622788])
    longitude: float = Field(examples=[77.213033])


class DigipinRequest(Request):
    digipin: str = Field(min_length=1, max_length=20, examples=["39J49LL8T4"])


class AddressRequest(Request):
    address: str = Field(
        min_length=1,
        max_length=500,
        examples=["Flat 302, 3rd Floor, Sector 62, Noida, Uttar Pradesh 201301"],
    )


class MapLinksOut(BaseModel):
    coordinates: str = Field(description='"lat,lng", pastes into most map search boxes')
    geo_uri: str = Field(description="RFC 5870 geo: URI, opens the map app on phones")
    google_maps_url: str
    openstreetmap_url: str


class Bounds(BaseModel):
    min_latitude: float
    max_latitude: float
    min_longitude: float
    max_longitude: float


class PointOut(BaseModel):
    digipin: str = Field(description="10 characters, no separators")
    formatted: str = Field(description="Display form, for example 39J-49L-L8T4")
    latitude: float
    longitude: float
    bounds: Bounds = Field(description="The DIGIPIN cell, about 3.8 m x 3.8 m")
    map: MapLinksOut


class FieldOut(BaseModel):
    value: str
    confidence: float = Field(ge=0, le=1)
    source: str = Field(
        default="text",
        description="text (read from the address), lookup (matched to an official name) "
        "or pincode (filled in from the PIN code)",
    )


class ParsedOut(BaseModel):
    unit: FieldOut | None = None
    floor: FieldOut | None = None
    street: FieldOut | None = None
    locality: FieldOut | None = None
    landmark: FieldOut | None = None
    city: FieldOut | None = None
    district: FieldOut | None = None
    state: FieldOut | None = None
    pincode: FieldOut | None = None
    warnings: list[str] = []
    formatted: str | None = Field(
        default=None, description="The street, locality and landmark part, rewritten with commas"
    )
    normalized: str | None = Field(
        default=None, description="All fields in one standard order, small to large"
    )


class GeocodeOut(BaseModel):
    query: str
    match_level: str = Field(description="street, locality, city or pincode")
    display_name: str
    importance: float | None
    candidates: int
    source: str = Field(default="geocoder", description="geocoder or pincode_centroid")
    area_prefix: str | None = Field(
        default=None, description="DIGIPIN prefix of the PIN code area, if the PIN is known"
    )
    inside_pin_area: bool | None = Field(
        default=None, description="True when the point was checked against the PIN code area"
    )
    confirmed: list[str] = Field(
        default_factory=list,
        description="Levels the result agreed with: state, district, city, pincode",
    )


class AlternativeOut(BaseModel):
    display_name: str
    importance: float | None
    digipin: str
    latitude: float
    longitude: float
    map: MapLinksOut


class ClarificationOut(BaseModel):
    needed: bool = Field(description="True when a person should confirm the location")
    reasons: list[str] = Field(description="Plain-language reasons, safe to show to a user")
    unmatched: list[str] = Field(description="Parts of the address the map did not know")
    alternatives: list[AlternativeOut] = Field(
        description="Other places found for the same search, best first. Empty if not needed"
    )


class ResolveOut(PointOut):
    parsed: ParsedOut
    geocode: GeocodeOut
    clarification: ClarificationOut


class PrefixRequest(Request):
    digipin: str = Field(
        min_length=1, max_length=20, description="1 to 10 characters", examples=["39J49LL8T4"]
    )
    level: int | None = Field(
        default=None, ge=1, le=10, description="How many characters to keep. Default: all given"
    )


class CompareRequest(Request):
    a: str = Field(min_length=1, max_length=20, examples=["39J49LL8T4"])
    b: str = Field(min_length=1, max_length=20, examples=["39J438TJC7"])


class AreaOut(BaseModel):
    prefix: str
    level: int
    bounds: Bounds
    center_latitude: float
    center_longitude: float
    height_m: float = Field(description="North-south size, approximate")
    width_m: float = Field(description="East-west size at this latitude, approximate")
    map: MapLinksOut


class CompareOut(BaseModel):
    first: PointOut
    second: PointOut
    common_prefix: str = Field(description="Longest shared start, empty if none")
    common_length: int
    distance_m: float = Field(description="Between the two cell centres")


class AddressHint(BaseModel):
    display_name: str
    components: dict[str, str]


class ReverseOut(PointOut):
    address: AddressHint = Field(description="Nearest known address, a hint and not a guarantee")


class HealthOut(BaseModel):
    status: str
    auth_required: bool


class ErrorOut(BaseModel):
    code: str
    message: str
    details: object | None = None
    traceId: str


# ---- saved places ----------------------------------------------------------------------


class PlaceCreate(Request):
    label: str = Field(min_length=1, max_length=100, examples=["Sharma ji ka ghar"])
    notes: str | None = Field(default=None, max_length=500, examples=["Blue gate, ring twice"])
    digipin: str | None = Field(default=None, min_length=1, max_length=20, examples=["39J49LL8T4"])
    latitude: float | None = None
    longitude: float | None = None
    consent: bool = Field(description="must be true: the person agreed to store this place")

    @model_validator(mode="after")
    def _one_location(self) -> PlaceCreate:
        if not self.consent:
            raise ValueError("consent must be true to save a place")
        has_pair = self.latitude is not None and self.longitude is not None
        has_half = (self.latitude is None) != (self.longitude is None)
        if has_half or (self.digipin is None) == (not has_pair):
            raise ValueError("send either digipin, or both latitude and longitude")
        return self


class PlaceUpdate(Request):
    label: str | None = Field(default=None, min_length=1, max_length=100)
    notes: str | None = Field(default=None, max_length=500)
    digipin: str | None = Field(default=None, min_length=1, max_length=20)
    latitude: float | None = None
    longitude: float | None = None

    @model_validator(mode="after")
    def _one_location(self) -> PlaceUpdate:
        has_pair = self.latitude is not None and self.longitude is not None
        has_half = (self.latitude is None) != (self.longitude is None)
        if has_half or (self.digipin is not None and has_pair):
            raise ValueError("send either digipin, or both latitude and longitude, not both")
        return self


class PlaceOut(BaseModel):
    id: str
    label: str
    notes: str | None
    digipin: str
    formatted: str
    latitude: float
    longitude: float
    map: MapLinksOut
    created_at: datetime
    updated_at: datetime


class ShareCreate(Request):
    expires_in_hours: int = Field(default=168, ge=1, le=720, description="1 hour to 30 days")


class ShareOut(BaseModel):
    id: str
    created_at: datetime
    expires_at: datetime
    revoked: bool
    active: bool


class ShareCreatedOut(ShareOut):
    token: str = Field(description="shown once, only its hash is stored")
    path: str = Field(description="open this path on the API host to read the place, no key needed")


class SharedPlaceOut(BaseModel):
    label: str
    notes: str | None
    digipin: str
    formatted: str
    latitude: float
    longitude: float
    map: MapLinksOut
    expires_at: datetime


class ErasedOut(BaseModel):
    deleted: int


# ---- feedback (F33) and access notes (P4) ------------------------------------------------


def _check_fields(value: dict[str, str]) -> dict[str, str]:
    for name, text in value.items():
        if name not in _FIELDS:
            raise ValueError(f"unknown field {name!r}")
        if len(text) > 200:
            raise ValueError(f"{name} is longer than 200 characters")
    return value


class FeedbackCreate(Request):
    consent: bool = Field(description="must be true: the person agreed to this being stored")
    purpose: Literal["production", "calibration"] = "production"
    input_text: str = Field(min_length=1, max_length=500)
    parsed: dict[str, str] = Field(default_factory=dict, description="fields as the API returned")
    match_level: str | None = Field(default=None, max_length=16)
    server_latitude: float | None = Field(default=None, ge=-90, le=90)
    server_longitude: float | None = Field(default=None, ge=-180, le=180)
    device_latitude: float | None = Field(default=None, ge=-90, le=90)
    device_longitude: float | None = Field(default=None, ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0, le=1_000_000)
    final_latitude: float = Field(ge=-90, le=90)
    final_longitude: float = Field(ge=-180, le=180)
    at_address: bool = Field(description="the person said they were at this address")
    dragged: bool = Field(description="the person moved the pin to the exact spot")
    device_type: Literal["phone", "tablet", "laptop", "unknown"] = "unknown"
    corrected_fields: dict[str, str] = Field(
        default_factory=dict,
        description="every field the person reviewed, with the value they kept or typed",
    )

    @model_validator(mode="after")
    def _check(self) -> FeedbackCreate:
        if not self.consent:
            raise ValueError("consent must be true to store feedback")
        _check_fields(self.parsed)
        _check_fields(self.corrected_fields)
        if (self.server_latitude is None) != (self.server_longitude is None):
            raise ValueError("send both server_latitude and server_longitude, or neither")
        if (self.device_latitude is None) != (self.device_longitude is None):
            raise ValueError("send both device_latitude and device_longitude, or neither")
        if self.accuracy_m is not None and self.device_latitude is None:
            raise ValueError("accuracy_m needs the device point it describes")
        return self


class FeedbackAccepted(BaseModel):
    id: str
    status: str = Field(description="pending: the worker has not derived trust yet")


class FeedbackOut(BaseModel):
    id: str
    status: str  # pending, done, or failed after repeated errors
    attempts: int
    last_error: str | None
    purpose: str
    created_at: datetime
    input_text: str
    parsed: dict[str, str]
    match_level: str | None
    server_latitude: float | None
    server_longitude: float | None
    parser_version: str
    geocoder: str
    device_latitude: float | None
    device_longitude: float | None
    accuracy_m: float | None
    final_latitude: float
    final_longitude: float
    at_address: bool
    dragged: bool
    device_type: str
    corrected_fields: dict[str, str]
    tier: str | None
    error_m: float | None
    device_gap_m: float | None
    fields_right: bool | None
    wrong_fields: list[str]
    reverse_check: dict[str, str]
    blame: str | None


NoteKind = Literal["entrance", "gate", "access", "parking", "warning", "other"]


class NoteCreate(Request):
    kind: NoteKind = "other"
    text: str = Field(min_length=1, max_length=300, examples=["Rear gate, guard needs a call"])
    digipin: str | None = Field(default=None, min_length=1, max_length=20)
    latitude: float | None = None
    longitude: float | None = None
    consent: bool = Field(description="must be true: no personal details are in the note")

    @model_validator(mode="after")
    def _one_location(self) -> NoteCreate:
        if not self.consent:
            raise ValueError("consent must be true to add a note")
        has_pair = self.latitude is not None and self.longitude is not None
        has_half = (self.latitude is None) != (self.longitude is None)
        if has_half or (self.digipin is None) == (not has_pair):
            raise ValueError("send either digipin, or both latitude and longitude")
        return self


class NoteOut(BaseModel):
    id: str
    digipin: str
    formatted: str
    kind: str
    text: str
    confirmations: int
    created_at: datetime
