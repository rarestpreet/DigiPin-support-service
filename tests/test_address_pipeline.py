"""The two-part pipeline: lookup of PIN, state, district and city, then format and parse the rest."""

from __future__ import annotations

import csv
import random
from pathlib import Path

import pytest

from digipin_api.core.address import RuleFormatter, locate, normalized_address, parse_with_lookup

LOCATIONS = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "locations.csv"


def values(parsed) -> dict[str, str]:
    return {k: v.value for k, v in parsed.fields.items() if v}


# --- part 1: lookup -----------------------------------------------------------------------------


def test_pin_code_fills_state_and_district_that_the_text_leaves_out():
    found = locate("Sector 62, Noida 201301")
    assert found.state.value == "Uttar Pradesh" and found.state.source == "pincode"
    assert found.district.value == "Gautam Buddha Nagar" and found.district.source == "pincode"
    assert found.city.value == "Noida"
    assert found.remainder == "Sector 62"


def test_names_in_the_text_are_matched_and_taken_out_of_the_rest():
    found = locate("Plot 5, Tilak Road, Nashik, Nashik, Maharashtra 422002")
    assert (found.city.value, found.district.value, found.state.value) == (
        "Nashik",
        "Nashik",
        "Maharashtra",
    )
    assert found.remainder == "Plot 5, Tilak Road"


@pytest.mark.parametrize(
    ("typo", "expected"),
    [("Banglore", "Bengaluru"), ("Gurgaon", "Gurugram"), ("Bombay", "Mumbai")],
)
def test_old_and_misspelt_city_names_are_matched(typo, expected):
    assert locate(f"MG Road, {typo}, Karnataka").city.value == expected


def test_a_misspelt_state_is_matched_with_lower_confidence():
    found = locate("Gandhi Marg, Jaipur, Rajsthan 302001")
    assert found.state.value == "Rajasthan"
    assert found.state.confidence < 0.9


def test_a_pin_that_belongs_to_another_state_is_reported():
    found = locate("MG Road, Pune, Maharashtra 560100")  # 560100 is Bengaluru
    assert any("belongs to Karnataka" in w for w in found.warnings)
    assert found.state.value == "Maharashtra"  # the text is kept, the conflict is reported


def test_an_unknown_pin_is_reported_not_trusted():
    found = locate("Main Road, Pune 999999")
    assert found.pin_info is None
    assert any("999999" in w for w in found.warnings)


def test_a_place_name_inside_a_longer_name_is_not_taken():
    found = locate("Plot 5, Hyderabad Colony, Pune, Maharashtra")
    assert found.city.value == "Pune"
    assert "Hyderabad Colony" in found.remainder


def test_a_name_unknown_to_the_lists_still_gets_district_from_the_pin():
    parsed = parse_with_lookup("Flat 4, Zorbapur Heights, Gurugram 122001")
    assert parsed.value("district") == "Gurugram"
    assert parsed.value("state") == "Haryana"


# --- part 2: formatter --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("h.no. 74/13 tilak rd", "h.no. 74/13, tilak rd"),
        ("1st fl govind towers sapphire street", "1st Floor, govind towers, sapphire street"),
        ("634/C Tilak Nagar", "634/C, Tilak Nagar"),
        (
            "plot 27 royal heights next to green hospital",
            "plot 27, royal heights, next to green hospital",
        ),
        ("Sector 62, Near Durga Temple", "Sector 62, Near Durga Temple"),  # already formatted
    ],
)
def test_formatter_puts_commas_between_pieces(raw, expected):
    assert RuleFormatter().format(raw) == expected


def test_formatter_keeps_every_word():
    raw = "flat 130 1st fl kamal society hari lane village shantipur near raj school"
    formatted = RuleFormatter().format(raw)
    assert formatted.replace(",", "").lower().replace("floor", "fl").split() == raw.split()


# --- whole pipeline -----------------------------------------------------------------------------


def test_text_without_commas_is_parsed_into_fields():
    parsed = parse_with_lookup(
        "FLAT 130 1ST FL GOVIND TOWERS SAPPHIRE STREET KOCHI ERNAKULAM KERALA 682011"
    )
    got = values(parsed)
    assert got["unit"] == "130"
    assert got["street"].lower() == "sapphire street"
    assert (got["city"], got["district"], got["state"], got["pincode"]) == (
        "Kochi",
        "Ernakulam",
        "Kerala",
        "682011",
    )


def test_normalized_address_uses_one_order():
    parsed = parse_with_lookup("near durga temple, sector 62, noida, up 201301")
    assert normalized_address(parsed).endswith("Noida, Gautam Buddha Nagar, Uttar Pradesh 201301")


def test_generated_messy_addresses_keep_city_district_state_and_pin():
    """200 seeded rows of the hardest style (no commas, all lower or upper case)."""
    with LOCATIONS.open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["style"] == "messy"]
    seed = 20261201
    rows = random.Random(seed).sample(rows, 200)
    misses = []
    for row in rows:
        got = values(parse_with_lookup(row["text"]))
        for name in ("city", "district", "state", "pincode"):
            if got.get(name, "").lower() != row[name].lower():
                misses.append((row["id"], name, row[name], got.get(name)))
    assert len(misses) <= 8, f"seed {seed}: {len(misses)} misses of 800, first: {misses[:5]}"
