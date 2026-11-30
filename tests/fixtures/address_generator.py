"""Seeded address generator for parser tests.

Each address is assembled from stored pieces, so the correct answer for every field is known by
construction. Pools of names the parser's reference lists do not contain are included on purpose,
so the parser cannot pass just by looking names up.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

from digipin_api.core.address.reference import load_reference, norm

FIELDS = ("unit", "floor", "street", "locality", "landmark", "city", "district", "state", "pincode")

UNITS = ["302", "12", "B-12", "45/A", "7", "1204", "C-3", "88"]
FLOORS = [
    ("0", ["Ground Floor"]),
    ("1", ["1st Floor", "First Floor"]),
    ("2", ["2nd Floor"]),
    ("3", ["3rd Floor", "Floor 3"]),
    ("4", ["4th Floor"]),
    ("7", ["7th Floor"]),
    ("top", ["Top Floor"]),
]
LANDMARKS = [
    "Durga Temple",
    "City Mall",
    "SBI Bank",
    "Railway Station",
    "Government School",
    "Hanuman Mandir",
    "Apollo Hospital",
    "Petrol Pump",
    "Sharma Sweets",
    "Water Tank",
]
STREET_NAMES = [
    "Gandhi",
    "Subhash",
    "Nehru",
    "Patel",
    "Ambedkar",
    "Tilak",
    "Station",
    "Church",
    "Temple",
    "Market",
    "School",
    "Canal",
    "Lal Bahadur Shastri",
    "Mahatma Gandhi",
    "Rani Laxmibai",
    "Vivekananda",
    "Ashok",
    "Shivaji",
]
STREET_SUFFIXES = ["Road", "Street", "Marg", "Lane", "Avenue"]
LOCALITY_NAMES = [
    "Rajiv",
    "Shanti",
    "Gokul",
    "Anand",
    "Laxmi",
    "Vijay",
    "Krishna",
    "Saraswati",
    "Green Valley",
    "Sunrise",
    "Maple",
    "Lotus",
]
LOCALITY_SUFFIXES = ["Nagar", "Colony", "Vihar", "Enclave", "Extension", "Society"]
TOWNS = [
    "Noida",
    "Navi Mumbai",
    "Kalyan",
    "Ulhasnagar",
    "Greater Noida",
    "Whitefield",
    "Dwarka",
    "Rohini",
    "Vasai",
    "Bhiwandi",
    "Kharwal",
    "Dhanpuri",
    "Sundarpur",
    "Meghnad",
    "Torpur",
    "Aranya",
    "Bilsi",
    "Chandanpur",
]
UNSEEN_DISTRICTS = ["Kharwal", "Dhanpuri Rural", "Meghnad", "Torpur", "Aranya", "Chandanpur"]

ABBREVIATE = [
    ("Road", "Rd"),
    ("Sector", "Sec"),
    ("Near", "Nr"),
    ("Opposite", "Opp"),
    ("Floor", "Flr"),
    ("Extension", "Ext"),
    ("Colony", "Col"),
    ("Phase", "Ph"),
]
SEPARATORS = [", ", " , ", "; ", " | ", "\n", ",, ", ",  "]
CONNECTIVES = ["Near", "Nr.", "Opp", "Opposite", "Behind", "Beside"]
UNIT_PHRASES = [
    "Flat {}",
    "Flat No. {}",
    "H.No {}",
    "Plot {}",
    "Shop {}",
    "Flat-{}",
    "Apt {}",
    "{}",
]


@dataclass
class Case:
    text: str
    expected: dict[str, str]
    seed: int
    group: str
    tags: set[str] = field(default_factory=set)


def _compare_form(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", value.casefold())).strip()


def same(expected: str, got: str | None) -> bool:
    return got is not None and _compare_form(expected) == _compare_form(got)


def _pincode(rng: random.Random) -> str:
    return str(rng.randint(1, 8)) + "".join(str(rng.randint(0, 9)) for _ in range(5))


def _pick_state_and_district(rng, ref, want_district: bool):
    districts = list(ref.districts.values())
    name, states = rng.choice(districts)
    state = sorted(states)[0]
    return state, name if want_district else None


def _city(rng, ref) -> str:
    while True:
        town = rng.choice(TOWNS)
        if norm(town) not in ref.districts:  # a city must not double as a listed district
            return town


def build_case(seed: int, group: str) -> Case:
    """group: clean | messy | unseen_keyword | unseen_plain"""
    rng = random.Random(seed)
    ref = load_reference()
    expected: dict[str, str] = {}
    parts: dict[str, str] = {}

    if rng.random() < 0.85:
        unit = rng.choice(UNITS)
        expected["unit"] = unit
        parts["unit"] = rng.choice(UNIT_PHRASES if group != "clean" else UNIT_PHRASES[:3]).format(
            unit
        )
    if rng.random() < 0.5:
        value, phrases = rng.choice(FLOORS)
        expected["floor"] = value
        parts["floor"] = rng.choice(phrases)
    if rng.random() < 0.9:
        street = f"{rng.choice(STREET_NAMES)} {rng.choice(STREET_SUFFIXES)}"
        expected["street"] = street
        parts["street"] = street
    if rng.random() < 0.8:
        kind = rng.random()
        if kind < 0.3:
            locality = f"Sector {rng.randint(1, 140)}"
        elif kind < 0.4:
            locality = f"Phase {rng.randint(1, 9)}"
        else:
            locality = f"{rng.choice(LOCALITY_NAMES)} {rng.choice(LOCALITY_SUFFIXES)}"
        expected["locality"] = locality
        parts["locality"] = locality
    if rng.random() < 0.5:
        landmark = rng.choice(LANDMARKS)
        expected["landmark"] = landmark
        parts["landmark"] = f"{rng.choice(CONNECTIVES)} {landmark}"

    tail: list[str] = []
    state, listed = _pick_state_and_district(rng, ref, want_district=rng.random() < 0.5)
    expected["state"] = state
    if group in ("unseen_keyword", "unseen_plain"):
        district_name = rng.choice(UNSEEN_DISTRICTS)
        district_text = f"Dist. {district_name}" if group == "unseen_keyword" else district_name
        expected["district"] = district_name
        expected["city"] = _city(rng, ref)
        while norm(expected["city"]) == norm(district_name):
            expected["city"] = _city(rng, ref)
        tail += [expected["city"], district_text]
    else:
        expected["city"] = _city(rng, ref)
        tail.append(expected["city"])
        if listed:
            expected["district"] = listed
            tail.append(listed)
    state_text = state
    if group == "messy":
        alias = [a for s in load_alias_pairs(ref) for a in s[1] if s[0] == state]
        code = [c for c, n in ref.state_codes.items() if n == state]
        options = [state] + alias + [c for c in code]
        state_text = rng.choice(options)
    tail.append(state_text)
    if rng.random() < 0.8:
        pin = _pincode(rng)
        expected["pincode"] = pin
        tail.append(
            rng.choice([pin, f"PIN: {pin}", f"Pincode {pin}", f"{pin[:3]} {pin[3:]}"])
            if group == "messy"
            else pin
        )

    lead_keys = [k for k in ("unit", "floor", "street", "locality", "landmark") if k in parts]
    if group == "messy":
        rng.shuffle(lead_keys)
    leading = [parts[k] for k in lead_keys]

    pieces = leading + tail
    if group == "messy":
        pieces = [_mess(rng, p) for p in pieces]
        text = "".join(p + rng.choice(SEPARATORS) for p in pieces[:-1]) + pieces[-1]
    else:
        text = ", ".join(pieces)
    return Case(text=text, expected=expected, seed=seed, group=group)


def load_alias_pairs(ref):
    import json
    from importlib import resources

    raw = json.loads(
        (resources.files("digipin_api.core") / "data" / "states.json").read_text("utf-8")
    )
    return [(s["name"], s["aliases"]) for s in raw]


def _mess(rng: random.Random, piece: str) -> str:
    for long, short in ABBREVIATE:
        if long in piece and rng.random() < 0.6:
            piece = piece.replace(long, rng.choice([short, short + "."]))
    style = rng.random()
    if style < 0.25:
        piece = piece.lower()
    elif style < 0.4:
        piece = piece.upper()
    return piece
