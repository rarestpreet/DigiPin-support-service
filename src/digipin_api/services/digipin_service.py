from __future__ import annotations

from dataclasses import dataclass

from digipin_api.core import digipin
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
