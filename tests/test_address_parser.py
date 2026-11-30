"""Address parsing accuracy on seeded generated addresses.

Each address is assembled from known pieces (tests/fixtures/address_generator.py), so the correct
field for every piece is known. The seed and the address are printed on failure.
"""

from __future__ import annotations

import pytest

from digipin_api.core.address import parse_address
from tests.fixtures.address_generator import FIELDS, build_case, same

CASES_PER_GROUP = 400
BASE_SEED = 7000


def _score(group: str, count: int = CASES_PER_GROUP):
    correct = dict.fromkeys(FIELDS, 0)
    total = dict.fromkeys(FIELDS, 0)
    false_positive = dict.fromkeys(FIELDS, 0)
    failures = []
    for i in range(count):
        case = build_case(BASE_SEED + i, group)
        parsed = parse_address(case.text)
        for name in FIELDS:
            got = parsed.value(name)
            if name in case.expected:
                total[name] += 1
                if same(case.expected[name], got):
                    correct[name] += 1
                else:
                    failures.append((case.seed, case.text, name, case.expected[name], got))
            elif got is not None:
                false_positive[name] += 1
                failures.append((case.seed, case.text, name, None, got))
    return correct, total, false_positive, failures


def _describe(failures, limit=6):
    return "\n".join(
        f"  seed={s} field={n} expected={e!r} got={g!r}\n    text={t!r}"
        for s, t, n, e, g in failures[:limit]
    )


def _assert_floor(group, minimum, fields=FIELDS):
    correct, total, false_positive, failures = _score(group)
    for name in fields:
        accuracy = correct[name] / total[name]
        assert accuracy >= minimum[name], (
            f"{group}/{name}: accuracy {accuracy:.3f} below {minimum[name]}\n"
            f"{_describe([f for f in failures if f[2] == name])}"
        )
        assert false_positive[name] <= 0.02 * CASES_PER_GROUP, (
            f"{group}/{name}: {false_positive[name]} false positives\n"
            f"{_describe([f for f in failures if f[2] == name and f[3] is None])}"
        )


def test_documented_sample_address():
    parsed = parse_address(
        "Flat 302, 3rd Floor, Near Durga Temple, Sector 62, Noida, Gautam Buddha Nagar, "
        "Uttar Pradesh 201301"
    )
    got = {n: parsed.value(n) for n in FIELDS}
    assert got == {
        "unit": "302",
        "floor": "3",
        "street": None,
        "locality": "Sector 62",
        "landmark": "Durga Temple",
        "city": "Noida",
        "district": "Gautam Buddha Nagar",
        "state": "Uttar Pradesh",
        "pincode": "201301",
    }


def test_clean_addresses_every_field_is_correct():
    _assert_floor("clean", dict.fromkeys(FIELDS, 1.0))


def test_messy_addresses_shuffled_abbreviated_and_mis_cased():
    floor = dict.fromkeys(FIELDS, 0.995)
    _assert_floor("messy", floor)


def test_unseen_districts_with_the_district_keyword():
    _assert_floor("unseen_keyword", dict.fromkeys(FIELDS, 0.995))


@pytest.mark.xfail(
    reason="Documented limit: an unlisted district with no keyword cannot be told from a locality",
    strict=False,
)
def test_unseen_districts_without_a_keyword_are_not_reliable():
    _assert_floor("unseen_plain", {**dict.fromkeys(FIELDS, 0.97)})
