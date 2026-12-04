"""Trust tiers and the two-signal evaluation: pure logic, so it is tested (decision 24)."""

from __future__ import annotations

import pytest

from lockin_api.core import trust


@pytest.mark.parametrize(
    ("at_address", "accuracy", "dragged", "tier"),
    [
        (True, 10, False, "gold"),
        (True, 30, False, "gold"),
        (True, 5000, True, "gold"),  # a bad device reading, but the person dragged the pin
        (True, None, True, "gold"),
        (True, 60, False, "silver"),
        (True, 100, False, "silver"),
        (True, 101, False, "unusable"),
        (True, None, False, "unusable"),
        (False, 5, True, "unusable"),  # not at the address: the pin says nothing about it
        (False, 5, False, "unusable"),
    ],
)
def test_pin_tier_uses_only_the_pin_quality(at_address, accuracy, dragged, tier):
    assert trust.pin_tier(at_address, accuracy, dragged) == tier


@pytest.mark.parametrize(
    ("tier", "right", "error", "expected"),
    [
        ("gold", True, 10, "success"),
        ("silver", True, 500, "map_gap"),
        ("gold", False, 10, "hidden_parser_error"),
        ("gold", False, 500, "best_training_example"),
        ("unusable", True, 10, None),
        ("gold", None, 10, None),
        ("gold", True, None, None),
        ("gold", True, trust.SMALL_ERROR_M, "success"),
    ],
)
def test_blame_table(tier, right, error, expected):
    assert trust.blame(tier, right, error) == expected


def test_distance_known_value():
    # one degree of latitude is about 111.2 km
    assert trust.distance_m(28.0, 77.0, 29.0, 77.0) == pytest.approx(111_195, rel=0.001)
    assert trust.distance_m(28.6, 77.2, 28.6, 77.2) == 0


def test_holdout_is_stable_and_about_the_right_share():
    ids = [f"rec{i}" for i in range(5000)]
    flags = [trust.is_holdout(i) for i in ids]
    assert flags == [trust.is_holdout(i) for i in ids]
    assert 0.17 < sum(flags) / len(flags) < 0.23


def test_percentile_and_margin():
    assert trust.percentile([1, 2, 3, 4, 5], 0.5) == 3
    assert trust.percentile([], 0.5) is None
    assert trust.margin_of_error(400) == pytest.approx(0.0294, abs=0.001)  # decision 18: about 3 %
    assert trust.margin_of_error(20) == pytest.approx(0.1315, abs=0.001)  # and about 13 %
    assert trust.margin_of_error(0) is None


def test_calibration_buckets_count_and_truthfulness():
    rows = [(5, 3), (8, 20), (25, 10), (500, 2000), (5000, 30000)]
    table = trust.calibration_buckets(rows)
    assert sum(b["n"] for b in table) == len(rows)
    assert table[0]["n"] == 2 and table[0]["within_reported"] == 0.5
    assert table[-1]["n"] == 1 and table[-1]["median_gap_m"] == 30000
    assert table[1]["within_reported"] == 1.0
