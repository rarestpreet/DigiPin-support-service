from __future__ import annotations

import math
from dataclasses import dataclass

from digipin_api.core import digipin
from digipin_api.core.errors import InvalidDigipin
from digipin_api.core.mapcodes import MapLinks, map_links


@dataclass(frozen=True)
class Point:
    """A DIGIPIN with the point it stands for."""

    digipin: str
    formatted: str
    latitude: float
    longitude: float
    cell: digipin.Cell
    map: MapLinks


def encode_point(latitude: float, longitude: float) -> Point:
    """Coordinates to DIGIPIN. The reported point is the input, the cell is the DIGIPIN's."""
    code = digipin.encode(latitude, longitude)
    return Point(
        code,
        digipin.format_digipin(code),
        latitude,
        longitude,
        digipin.decode(code),
        map_links(latitude, longitude),
    )


def decode_point(code: str) -> Point:
    """DIGIPIN to the centre of its cell."""
    cell = digipin.decode(code)
    normalized = digipin.normalize_digipin(code)
    return Point(
        normalized,
        digipin.format_digipin(normalized),
        cell.center_lat,
        cell.center_lon,
        cell,
        map_links(cell.center_lat, cell.center_lon),
    )


_METRES_PER_DEGREE = 111_195  # mean Earth radius 6,371 km, so a good approximation everywhere


@dataclass(frozen=True)
class Area:
    """The square named by a DIGIPIN prefix."""

    prefix: str
    level: int
    cell: digipin.Cell
    height_m: float  # north-south
    width_m: float  # east-west, shrinks with latitude
    map: MapLinks


def prefix_area(code: str, level: int | None = None) -> Area:
    """The square of the first `level` characters of a DIGIPIN (default: all characters given)."""
    full = digipin.normalize_prefix(code)
    level = len(full) if level is None else level
    if not 1 <= level <= len(full):
        raise InvalidDigipin(f"level must be between 1 and {len(full)} for this code")
    prefix = full[:level]
    cell = digipin.prefix_cell(prefix)
    height = (cell.max_lat - cell.min_lat) * _METRES_PER_DEGREE
    width = (
        (cell.max_lon - cell.min_lon) * _METRES_PER_DEGREE * math.cos(math.radians(cell.center_lat))
    )
    return Area(prefix, level, cell, height, width, map_links(cell.center_lat, cell.center_lon))


def _distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 6_371_000 * 2 * math.asin(math.sqrt(a))


@dataclass(frozen=True)
class Comparison:
    first: Point
    second: Point
    common_prefix: str
    distance_m: float  # between the two cell centres


def compare_codes(a: str, b: str) -> Comparison:
    """How close two DIGIPINs are: the shared prefix and the distance between their centres."""
    first, second = decode_point(a), decode_point(b)
    return Comparison(
        first,
        second,
        digipin.common_prefix(first.digipin, second.digipin),
        _distance_m(first.latitude, first.longitude, second.latitude, second.longitude),
    )
