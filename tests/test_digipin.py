"""DIGIPIN encode and decode: official examples, edge rules, round trips, invalid input.

Oracle: tests/fixtures/official_port.py, a port of the official India Post reference code.
"""

from __future__ import annotations

import math
import random
from fractions import Fraction

import pytest

from digipin_api.core.digipin import (
    ALPHABET,
    decode,
    encode,
    format_digipin,
    normalize_digipin,
)
from digipin_api.core.errors import CoordinatesOutOfBounds, InvalidDigipin
from tests.fixtures import official_port

SEED = 20261130


# official examples ---------------------------------------------------------------------


def test_official_spec_example_dak_bhawan():
    # Technical document, section 5: Dak Bhawan is 39J 49L L8T4
    assert encode(28.622788, 77.213033) == "39J49LL8T4"


def test_official_reference_code_example():
    # Comment in the official digipin.js: getDigiPin(13.11179621, 80.20264269) -> 4T396F42L7
    assert encode(13.11179621, 80.20264269) == "4T396F42L7"


def test_formatted_display_form():
    assert format_digipin("39J49LL8T4") == "39J-49L-L8T4"


# edge rules (spec section 3.4) ---------------------------------------------------------


def _line(level: int, k: int, minimum: Fraction) -> float:
    return float(minimum + Fraction(36 * k, 4**level))


def test_corners_of_the_bounding_box():
    assert encode(2.5, 63.5) == "LLLLLLLLLL"  # south-west corner is the L cell at every level
    assert encode(38.5, 99.5) == "8888888888"  # north-east corner: top row, right column
    assert encode(38.5, 63.5) == "FFFFFFFFFF"  # north-west
    assert encode(2.5, 99.5) == "TTTTTTTTTT"  # south-east


def test_point_on_vertical_line_belongs_to_east_cell():
    # longitude 72.5 is the line between level-1 columns 0 and 1; the point goes east (column 1)
    code = encode(20.0, 72.5)
    assert decode(code).min_lon == 72.5


def test_point_on_horizontal_line_belongs_to_north_cell():
    # latitude 11.5 is the line between level-1 rows 3 and 2 (from north); the point goes north
    code = encode(11.5, 80.0)
    assert decode(code).min_lat == 11.5


def test_intersection_belongs_to_north_east_cell():
    cell = decode(encode(11.5, 72.5))
    assert (cell.min_lat, cell.min_lon) == (11.5, 72.5)


def test_outer_edges_belong_to_south_and_west_cells():
    assert decode(encode(38.5, 80.0)).max_lat == 38.5
    assert decode(encode(20.0, 99.5)).max_lon == 99.5


def test_every_level_grid_line_matches_the_official_logic():
    rng = random.Random(SEED)
    for level in range(1, 11):
        n = 4**level
        for _ in range(25):
            lat = _line(level, rng.randrange(0, n + 1), Fraction(5, 2))
            lon = _line(level, rng.randrange(0, n + 1), Fraction(127, 2))
            assert encode(lat, lon) == official_port.get_digipin(lat, lon), (lat, lon)


# agreement with the official logic on many points --------------------------------------


def test_matches_the_official_logic_on_random_points():
    rng = random.Random(SEED)
    for _ in range(3000):
        lat, lon = rng.uniform(2.5, 38.5), rng.uniform(63.5, 99.5)
        assert encode(lat, lon) == official_port.get_digipin(lat, lon), (lat, lon)


def test_decode_centre_matches_the_official_logic():
    rng = random.Random(SEED)
    for _ in range(1000):
        code = encode(rng.uniform(2.5, 38.5), rng.uniform(63.5, 99.5))
        cell = decode(code)
        lat, lon = official_port.get_lat_lng(code)
        assert math.isclose(cell.center_lat, lat, abs_tol=1e-9)
        assert math.isclose(cell.center_lon, lon, abs_tol=1e-9)


# round trips and cell size -------------------------------------------------------------


def test_round_trip_point_is_inside_decoded_cell_and_centre_re_encodes():
    rng = random.Random(SEED)
    for _ in range(2000):
        lat, lon = rng.uniform(2.5, 38.5), rng.uniform(63.5, 99.5)
        code = encode(lat, lon)
        cell = decode(code)
        assert cell.min_lat <= lat <= cell.max_lat
        assert cell.min_lon <= lon <= cell.max_lon
        assert encode(cell.center_lat, cell.center_lon) == code


def test_cell_is_about_3_8_metres():
    cell = decode(encode(28.622788, 77.213033))
    assert math.isclose(cell.max_lat - cell.min_lat, 36 / 4**10, rel_tol=1e-9)
    assert math.isclose(cell.max_lon - cell.min_lon, 36 / 4**10, rel_tol=1e-9)


def test_prefix_of_nearby_points_is_shared():
    a = encode(28.622788, 77.213033)
    b = encode(28.622790, 77.213035)  # a few centimetres away
    assert a[:7] == b[:7]


def test_decode_accepts_hyphens_spaces_and_lower_case():
    reference = decode("39J49LL8T4")
    assert decode("39J-49L-L8T4") == reference
    assert decode(" 39j 49l l8t4 ") == reference
    assert normalize_digipin("39j-49l-l8t4") == "39J49LL8T4"


# invalid input -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lat", "lon"),
    [
        (2.4999, 77.0),
        (38.5001, 77.0),
        (20.0, 63.4999),
        (20.0, 99.5001),
        (0.0, 0.0),
        (float("nan"), 77.0),
        (20.0, float("inf")),
    ],
)
def test_out_of_bounds_coordinates_are_rejected(lat, lon):
    with pytest.raises(CoordinatesOutOfBounds):
        encode(lat, lon)


@pytest.mark.parametrize("value", ["20", None, True])
def test_non_numeric_coordinates_are_rejected(value):
    with pytest.raises(CoordinatesOutOfBounds):
        encode(value, 77.0)


@pytest.mark.parametrize(
    "code",
    [
        "",
        "39J49LL8T",
        "39J49LL8T44",
        "39J49LL8TG",
        "39J49LL8T!",
        "AAAAAAAAAA",
        "0123456789",
        None,
        12,
    ],
)
def test_invalid_digipin_is_rejected(code):
    with pytest.raises(InvalidDigipin):
        decode(code)


def test_alphabet_is_the_sixteen_official_symbols():
    assert ALPHABET == set("23456789CFJKLMPT")


# --- prefixes (P3) ---------------------------------------------------------------------------


def test_full_length_prefix_is_the_same_cell_as_decode():
    from digipin_api.core.digipin import decode, prefix_cell

    assert prefix_cell("39J49LL8T4") == decode("39J49LL8T4")


def test_every_longer_prefix_sits_inside_the_shorter_one():
    from digipin_api.core.digipin import prefix_cell

    code = "39J49LL8T4"
    for n in range(1, 10):
        outer, inner = prefix_cell(code[:n]), prefix_cell(code[: n + 1])
        assert outer.min_lat <= inner.min_lat and inner.max_lat <= outer.max_lat
        assert outer.min_lon <= inner.min_lon and inner.max_lon <= outer.max_lon


def test_prefix_square_shrinks_by_four_each_level():
    from digipin_api.core.digipin import prefix_cell

    first = prefix_cell("3")
    assert first.max_lat - first.min_lat == pytest.approx(9.0)  # 36 degrees / 4
    third = prefix_cell("39J")
    assert third.max_lat - third.min_lat == pytest.approx(36 / 64)


def test_encoded_point_lies_in_every_prefix_square():
    from digipin_api.core.digipin import encode, prefix_cell

    lat, lon = 28.622788, 77.213033
    code = encode(lat, lon)
    for n in range(1, 11):
        cell = prefix_cell(code[:n])
        assert cell.min_lat <= lat <= cell.max_lat
        assert cell.min_lon <= lon <= cell.max_lon


def test_common_prefix_of_nearby_and_distant_codes():
    from digipin_api.core.digipin import common_prefix

    assert common_prefix("39J49LL8T4", "39J49LL8T4") == "39J49LL8T4"
    assert common_prefix("39J49LL8T4", "39J438TJC7") == "39J4"
    assert common_prefix("39J49LL8T4", "4T396F42L7") == ""


@pytest.mark.parametrize("bad", ["", "39J49LL8T4X", "39G", "3"[:0]])
def test_prefix_rejects_empty_long_or_bad_characters(bad):
    from digipin_api.core.digipin import prefix_cell
    from digipin_api.core.errors import InvalidDigipin

    with pytest.raises(InvalidDigipin):
        prefix_cell(bad)
