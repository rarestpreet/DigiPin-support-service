"""Strings that open a point in a map: plain text, geo URI, and web map links."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MapLinks:
    coordinates: str  # "lat,lng", pastes into most map search boxes
    geo_uri: str  # RFC 5870, opens the default map app on phones
    google_maps_url: str
    openstreetmap_url: str


def map_links(latitude: float, longitude: float) -> MapLinks:
    lat = f"{latitude:.6f}"
    lon = f"{longitude:.6f}"
    pair = f"{lat},{lon}"
    return MapLinks(
        coordinates=pair,
        geo_uri=f"geo:{pair}",
        google_maps_url=f"https://www.google.com/maps/search/?api=1&query={lat}%2C{lon}",
        openstreetmap_url=f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=19/{lat}/{lon}",
    )
