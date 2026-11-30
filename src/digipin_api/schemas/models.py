"""Request and response models for the HTTP API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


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


class GeocodeOut(BaseModel):
    query: str
    match_level: str = Field(description="street, locality, city or pincode")
    display_name: str
    importance: float | None
    candidates: int


class ResolveOut(PointOut):
    parsed: ParsedOut
    geocode: GeocodeOut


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
