"""Line-by-line Python port of getDigiPin / getLatLngFromDigiPin from the official India Post
reference code (INDIAPOST-gov/digipin, src/digipin.js, Apache-2.0, file dated 2026-05-04).

It is used only as an independent oracle in tests. It keeps the official iterative floating
point arithmetic on purpose, so the exact-arithmetic encoder in the service can be compared
with it. The JavaScript file itself was read, not executed.
"""

from __future__ import annotations

import math

GRID = [["F", "C", "9", "8"], ["J", "3", "2", "7"], ["K", "4", "5", "6"], ["L", "M", "P", "T"]]
MIN_LAT, MAX_LAT, MIN_LON, MAX_LON = 2.5, 38.5, 63.5, 99.5


def get_digipin(lat: float, lon: float) -> str:
    if lat < MIN_LAT or lat > MAX_LAT or lon < MIN_LON or lon > MAX_LON:
        raise ValueError("out of range")
    min_lat, max_lat, min_lon, max_lon = MIN_LAT, MAX_LAT, MIN_LON, MAX_LON
    out = ""
    for _ in range(10):
        lat_div = (max_lat - min_lat) / 4
        lon_div = (max_lon - min_lon) / 4
        row = 3 - math.floor((lat - min_lat) / lat_div)
        col = math.floor((lon - min_lon) / lon_div)
        row = max(0, min(row, 3))
        col = max(0, min(col, 3))
        out += GRID[row][col]
        max_lat = min_lat + lat_div * (4 - row)
        min_lat = min_lat + lat_div * (3 - row)
        min_lon = min_lon + lon_div * col
        max_lon = min_lon + lon_div
    return out


def get_lat_lng(code: str) -> tuple[float, float]:
    min_lat, max_lat, min_lon, max_lon = MIN_LAT, MAX_LAT, MIN_LON, MAX_LON
    for ch in code:
        ri = ci = -1
        for r in range(4):
            for c in range(4):
                if GRID[r][c] == ch:
                    ri, ci = r, c
        lat_div = (max_lat - min_lat) / 4
        lon_div = (max_lon - min_lon) / 4
        lat1 = max_lat - lat_div * (ri + 1)
        lat2 = max_lat - lat_div * ri
        lon1 = min_lon + lon_div * ci
        lon2 = min_lon + lon_div * (ci + 1)
        min_lat, max_lat, min_lon, max_lon = lat1, lat2, lon1, lon2
    return (min_lat + max_lat) / 2, (min_lon + max_lon) / 2
