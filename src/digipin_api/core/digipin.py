"""DIGIPIN encode and decode, written from the India Post technical document.

The bounding box (2.5-38.5 N, 63.5-99.5 E) is split 4 x 4 at each of 10 levels. The cell
holding the point selects one symbol per level from a fixed labelled grid. Because the box is
36 degrees on each side, every grid line is an exact binary fraction, so exact rational
arithmetic (Fraction) removes all floating-point doubt about which side of a line a point is on.

Grid-line rule (spec section 3.4): a point on a vertical line belongs to the cell to the east,
on a horizontal line to the cell to the north, on an intersection to the north-east cell. The
two outer edges (38.5 N and 99.5 E) belong to the cell to the south and to the west.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

from digipin_api.core.errors import CoordinatesOutOfBounds, InvalidDigipin

GRID: tuple[tuple[str, ...], ...] = (
    ("F", "C", "9", "8"),
    ("J", "3", "2", "7"),
    ("K", "4", "5", "6"),
    ("L", "M", "P", "T"),
)
ALPHABET = frozenset(symbol for row in GRID for symbol in row)

LEVELS = 10
CODE_LENGTH = 10

MIN_LAT = Fraction(5, 2)
MAX_LAT = Fraction(77, 2)
MIN_LON = Fraction(127, 2)
MAX_LON = Fraction(199, 2)
_SPAN = Fraction(36)
_CELLS = 4**LEVELS  # cells per axis at level 10

_POSITION = {symbol: (row, col) for row, line in enumerate(GRID) for col, symbol in enumerate(line)}


@dataclass(frozen=True)
class Cell:
    """A decoded DIGIPIN cell. Bounds and centre are in degrees (EPSG:4326)."""

    min_lat: float
    max_lat: float
    min_lon: float
    max_lon: float
    center_lat: float
    center_lon: float


def _axis_index(value: Fraction, minimum: Fraction) -> int:
    """Index of the level-10 cell on one axis, counted from the south or west edge."""
    index = math.floor((value - minimum) * _CELLS / _SPAN)
    return min(index, _CELLS - 1)  # the outer max edge belongs to the last cell


def _check_number(name: str, value: float) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise CoordinatesOutOfBounds(f"{name} must be a finite number")
    return Fraction(value)


def encode(latitude: float, longitude: float) -> str:
    """Return the 10-character DIGIPIN (no separators) for a point inside the bounding box."""
    lat = _check_number("latitude", latitude)
    lon = _check_number("longitude", longitude)
    if not MIN_LAT <= lat <= MAX_LAT:
        raise CoordinatesOutOfBounds("latitude must be between 2.5 and 38.5")
    if not MIN_LON <= lon <= MAX_LON:
        raise CoordinatesOutOfBounds("longitude must be between 63.5 and 99.5")

    lat_index = _axis_index(lat, MIN_LAT)
    lon_index = _axis_index(lon, MIN_LON)

    symbols = []
    for level in range(LEVELS):
        shift = 4 ** (LEVELS - 1 - level)
        lat_digit = (lat_index // shift) % 4  # 0 is the southern band
        lon_digit = (lon_index // shift) % 4
        symbols.append(GRID[3 - lat_digit][lon_digit])  # grid row 0 is the northern band
    return "".join(symbols)


def normalize_digipin(raw: str) -> str:
    """Strip spaces and hyphens, upper-case, and validate. Raises InvalidDigipin.

    The official 2026 reference code rejects separators; this service accepts them as input
    for convenience and always returns the continuous form.
    """
    if not isinstance(raw, str):
        raise InvalidDigipin("DIGIPIN must be a string")
    code = raw.replace("-", "").replace(" ", "").upper()
    if len(code) != CODE_LENGTH:
        raise InvalidDigipin("DIGIPIN must have exactly 10 characters")
    bad = sorted({c for c in code if c not in ALPHABET})
    if bad:
        raise InvalidDigipin(
            "DIGIPIN may only use the characters 2 3 4 5 6 7 8 9 C F J K L M P T",
            details={"invalid_characters": bad},
        )
    return code


def format_digipin(code: str) -> str:
    """Display form with hyphens after the 3rd and 6th character, for example 39J-49L-L8T4."""
    code = normalize_digipin(code)
    return f"{code[:3]}-{code[3:6]}-{code[6:]}"


def normalize_prefix(raw: str) -> str:
    """Like normalize_digipin, but accepts 1 to 10 characters (a prefix names a larger square)."""
    if not isinstance(raw, str):
        raise InvalidDigipin("DIGIPIN must be a string")
    code = raw.replace("-", "").replace(" ", "").upper()
    if not 1 <= len(code) <= CODE_LENGTH:
        raise InvalidDigipin("a DIGIPIN prefix must have 1 to 10 characters")
    bad = sorted({c for c in code if c not in ALPHABET})
    if bad:
        raise InvalidDigipin(
            "DIGIPIN may only use the characters 2 3 4 5 6 7 8 9 C F J K L M P T",
            details={"invalid_characters": bad},
        )
    return code


def prefix_cell(prefix: str) -> Cell:
    """The square named by the first n characters (1 to 10) of a DIGIPIN.

    Every character divides the square 4 x 4 again, so a prefix of n characters is a square of
    36 / 4**n degrees on each side, and a full code is one of its smallest cells.
    """
    code = normalize_prefix(prefix)
    lat_index = 0
    lon_index = 0
    for symbol in code:
        row, col = _POSITION[symbol]
        lat_index = lat_index * 4 + (3 - row)
        lon_index = lon_index * 4 + col

    step = _SPAN / 4 ** len(code)
    min_lat = MIN_LAT + lat_index * step
    min_lon = MIN_LON + lon_index * step
    max_lat = min_lat + step
    max_lon = min_lon + step
    return Cell(
        min_lat=float(min_lat),
        max_lat=float(max_lat),
        min_lon=float(min_lon),
        max_lon=float(max_lon),
        center_lat=float(min_lat + step / 2),
        center_lon=float(min_lon + step / 2),
    )


def decode(digipin: str) -> Cell:
    """Return the cell (bounds and centre) for a DIGIPIN. Raises InvalidDigipin."""
    return prefix_cell(normalize_digipin(digipin))


def common_prefix(a: str, b: str) -> str:
    """The longest shared start of two DIGIPINs. Empty when they differ at the first character.

    A long shared prefix means the points sit in the same small square, but the reverse does not
    hold: two neighbours on either side of a grid line can share few characters.
    """
    first, second = normalize_digipin(a), normalize_digipin(b)
    length = 0
    while length < CODE_LENGTH and first[length] == second[length]:
        length += 1
    return first[:length]
