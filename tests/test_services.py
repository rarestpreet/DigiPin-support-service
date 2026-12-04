"""Address to DIGIPIN and DIGIPIN to address, using only the mock geocoder."""

from __future__ import annotations

import pytest

from lockin_api.core.digipin import encode
from lockin_api.core.errors import AddressNotFound, InvalidDigipin
from lockin_api.providers.mock import MockGeocoder, MockPlace
from lockin_api.services.address_service import resolve_address, reverse_digipin

DAK_BHAWAN = (28.622788, 77.213033)  # official DIGIPIN example, code 39J49LL8T4


@pytest.fixture
def geocoder() -> MockGeocoder:
    return MockGeocoder(
        [
            MockPlace(
                "Sansad Marg, New Delhi, Delhi, 110001",
                *DAK_BHAWAN,
                "Dak Bhawan, Sansad Marg, New Delhi, 110001",
                {"road": "Sansad Marg", "state": "Delhi"},
            ),
            MockPlace("Sector 62, Noida, Uttar Pradesh", 28.6273, 77.3649, "Sector 62, Noida"),
            MockPlace("Lucknow, Uttar Pradesh", 26.8467, 80.9462, "Lucknow, Uttar Pradesh"),
        ]
    )


def test_known_address_gives_the_expected_digipin(geocoder):
    result = resolve_address("Sansad Marg, New Delhi, Delhi 110001", geocoder)
    assert result.point.digipin == "39J49LL8T4"
    assert result.point.formatted == "39J-49L-L8T4"
    assert (result.point.latitude, result.point.longitude) == DAK_BHAWAN
    assert result.geocode.match_level == "street"


def test_digipin_is_the_encoding_of_the_geocoded_point(geocoder):
    result = resolve_address("Flat 5, Sector 62, Noida, Uttar Pradesh", geocoder)
    assert result.point.digipin == encode(28.6273, 77.3649)


def test_only_place_fields_are_sent_to_the_geocoder(geocoder):
    resolve_address(  # the mock knows nothing for this PIN, so only the queries matter
        "Flat 302, 3rd Floor, Near Durga Temple, Sector 62, Noida, Uttar Pradesh 201301",
        geocoder,
    )
    first_query = geocoder.queries[0]
    assert "302" not in first_query
    assert "Floor" not in first_query
    assert "Durga" not in first_query
    assert "Sector 62" in first_query and "Noida" in first_query


def test_falls_back_to_less_detail_when_the_street_is_unknown(geocoder):
    result = resolve_address("Flat 9, Unknown Road, Sector 62, Noida, Uttar Pradesh", geocoder)
    assert result.geocode.match_level == "locality"
    assert result.point.digipin == encode(28.6273, 77.3649)
    assert len(geocoder.queries) >= 2


def test_city_level_fallback(geocoder):
    result = resolve_address("Mystery Lane, Nowhere Nagar, Lucknow, Uttar Pradesh", geocoder)
    assert result.geocode.match_level == "city"
    assert result.point.digipin == encode(26.8467, 80.9462)


def test_unknown_address_raises_not_found(geocoder):
    with pytest.raises(AddressNotFound):
        resolve_address("Main Road, Atlantis, Kerala", geocoder)


def test_address_without_any_place_information_raises_not_found(geocoder):
    with pytest.raises(AddressNotFound):
        resolve_address("Flat 302, 3rd Floor", geocoder)
    assert geocoder.queries == []


def test_reverse_gives_the_nearest_known_address(geocoder):
    result = reverse_digipin("39J49LL8T4", geocoder)
    assert result.point.digipin == "39J49LL8T4"
    assert "Dak Bhawan" in result.address.display_name


def test_reverse_accepts_the_formatted_code(geocoder):
    assert reverse_digipin("39J-49L-L8T4", geocoder).point.digipin == "39J49LL8T4"


def test_reverse_of_an_invalid_digipin_raises(geocoder):
    with pytest.raises(InvalidDigipin):
        reverse_digipin("39J49LL8T", geocoder)


def test_reverse_with_nothing_nearby_raises_not_found(geocoder):
    far_away = encode(13.0827, 80.2707)  # Chennai, thousands of km from every mock place
    with pytest.raises(AddressNotFound):
        reverse_digipin(far_away, geocoder)


def test_address_to_digipin_and_back_returns_the_same_place(geocoder):
    code = resolve_address("Sansad Marg, New Delhi, Delhi 110001", geocoder).point.digipin
    assert "Dak Bhawan" in reverse_digipin(code, geocoder).address.display_name


# --- clarification (F21) ---------------------------------------------------------------------


def test_street_level_match_needs_no_clarification(geocoder):
    result = resolve_address("Sansad Marg, New Delhi, Delhi 110001", geocoder)
    assert not result.clarification.needed
    assert result.clarification.alternatives == []


def test_unknown_street_or_locality_asks_for_clarification_and_lists_alternatives():
    geocoder = MockGeocoder(
        [
            MockPlace("Electronic City, Karnataka", 12.8452, 77.6602, "Electronic City, Bengaluru"),
        ]
    )
    result = resolve_address("Netoyed, Electronic City, Karnataka", geocoder)
    assert result.geocode.match_level == "city"
    assert result.clarification.needed
    assert result.clarification.unmatched == ["Netoyed"]
    assert any("Netoyed" in reason for reason in result.clarification.reasons)
    assert len(result.clarification.alternatives) == 1
    assert result.clarification.alternatives[0].point.digipin == encode(12.8452, 77.6602)


def test_street_tier_is_not_claimed_when_the_address_has_no_street(geocoder):
    result = resolve_address("Sector 62, Noida, Uttar Pradesh", geocoder)
    assert result.geocode.match_level == "locality"


# --- PIN code area (progressive narrowing) -----------------------------------------------------

NOIDA = (28.5800, 77.3600)  # inside the area of PIN code 201301
GOA = (15.6751, 73.8108)  # a place with a similar name, far outside it


def test_result_outside_the_pin_area_is_rejected_and_the_pin_centre_is_used():
    geocoder = MockGeocoder(
        [MockPlace("Sector 62, Noida, Uttar Pradesh, 201301", *GOA, "Sector 62, Goa")]
    )
    result = resolve_address("Sector 62, Noida, Uttar Pradesh 201301", geocoder)
    assert result.geocode.source == "pincode_centroid"
    assert result.geocode.match_level == "pincode"
    assert result.clarification.needed
    assert result.geocode.area_prefix and result.point.digipin.startswith(
        result.geocode.area_prefix
    )


def test_result_inside_the_pin_area_is_accepted():
    geocoder = MockGeocoder(
        [MockPlace("Sector 62, Noida, Uttar Pradesh, 201301", *NOIDA, "Sector 62, Noida")]
    )
    result = resolve_address("Sector 62, Noida, Uttar Pradesh 201301", geocoder)
    assert result.geocode.source == "geocoder"
    assert result.geocode.inside_pin_area is True
    assert result.point.digipin == encode(*NOIDA)


def test_without_a_pin_the_area_check_is_skipped(geocoder):
    result = resolve_address("Sector 62, Noida, Uttar Pradesh", geocoder)
    assert result.geocode.inside_pin_area is None
    assert result.geocode.area_prefix is None


# ---- hierarchy check and bounded search (decision 23, T-041) ----

KARNATAKA_COMPONENTS = {"state": "Karnataka", "state_district": "Bengaluru Urban"}
GOA_COMPONENTS = {"state": "Goa", "state_district": "North Goa"}


def test_wrong_state_result_is_rejected_when_there_is_no_pin():
    wrong = MockPlace(
        "Electronic City, Bengaluru, Karnataka", *GOA, "Electronic City, Goa", GOA_COMPONENTS
    )
    result = None
    with pytest.raises(AddressNotFound):
        result = resolve_address("Electronic City, Bengaluru, Karnataka", MockGeocoder([wrong]))
    assert result is None


def test_right_state_result_is_accepted_and_reports_what_it_confirmed():
    place = MockPlace(
        "Electronic City, Bengaluru, Karnataka",
        12.84,
        77.66,
        "Electronic City, Bengaluru",
        {**KARNATAKA_COMPONENTS, "city": "Bengaluru"},
    )
    result = resolve_address("Electronic City, Bengaluru, Karnataka", MockGeocoder([place]))
    assert result.geocode.source == "geocoder"
    assert "state" in result.geocode.confirmed


def test_missing_components_are_not_a_contradiction():
    place = MockPlace("Electronic City, Bengaluru, Karnataka", 12.84, 77.66, "Electronic City", {})
    result = resolve_address("Electronic City, Bengaluru, Karnataka", MockGeocoder([place]))
    assert result.geocode.confirmed == ()


def test_candidate_that_agrees_on_more_levels_wins_over_a_more_important_one():
    q = "Electronic City, Bengaluru, Karnataka"
    loose = MockPlace(q, 12.0, 77.0, "Elsewhere", {})
    strict = MockPlace(
        q, 12.84, 77.66, "Electronic City", {**KARNATAKA_COMPONENTS, "city": "Bengaluru"}
    )
    result = resolve_address(q, MockGeocoder([loose, strict]))
    assert result.geocode.display_name == "Electronic City"


def test_a_pin_makes_the_search_stay_inside_the_pin_area_box():
    geocoder = MockGeocoder(
        [MockPlace("Sector 62, Noida, Uttar Pradesh, 201301", *NOIDA, "Sector 62, Noida")]
    )
    resolve_address("Sector 62, Noida, Uttar Pradesh 201301", geocoder)
    box = geocoder.bounds[0]
    assert box is not None and box.contains(*NOIDA) and not box.contains(*GOA)


def test_no_pin_but_a_known_district_sends_the_district_box():
    geocoder = MockGeocoder(
        [MockPlace("Lucknow, Uttar Pradesh", 26.8467, 80.9462, "Lucknow, Uttar Pradesh")]
    )
    resolve_address("Lucknow, Uttar Pradesh", geocoder)
    box = geocoder.bounds[0]
    assert box is not None and box.contains(26.8467, 80.9462) and not box.contains(*GOA)
