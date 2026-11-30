"""Generate synthetic Indian locations with a seeded random number generator (F17, first part).

Every location always has a city, district, state and PIN code (taken from
data/synthetic/places.csv). The other parts (house number, floor, building or society, street,
locality, landmark) are each included or left out at random, which also produces locations
with no official house number, such as "opposite the old temple".

The output is synthetic. Names are invented from generic words and PIN codes are drawn from a
plausible range for the city, so the coordinates of these places do not exist. Use the file to
test parsers, not to measure geocoding accuracy (that needs real, verified addresses).

    uv run python scripts/generate_locations.py --n 1000 --seed 42
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLACES = ROOT / "data" / "synthetic" / "places.csv"
STATES = ROOT / "src" / "digipin_api" / "core" / "data" / "states.json"
OUT = ROOT / "data" / "synthetic" / "locations.csv"

COLUMNS = [
    "id", "style", "text", "house_no", "floor", "building", "street", "locality", "landmark",
    "city", "district", "state", "pincode",
]  # fmt: skip

NAMES = """Anand Ashok Bharti Chandra Deep Durga Ganga Gandhi Govind Hari Indira Jawahar Kailash
Kamal Krishna Lakshmi Laxmi Madhav Mahavir Malviya Mayur Nehru Netaji Nirmal Patel Prem Rajendra
Raj Rama Sai Sardar Shanti Shiv Shyam Subhash Sunder Surya Tilak Tulsi Vijay Vikas Vinoba Yamuna
Green Blue Royal Silver Golden Lotus Orchid Palm Maple Cedar Pearl Sunrise Skyline Harmony
Riverside Lakeview Hilltop Meadow Garden Rose Jasmine Ivory Emerald Crystal Sapphire""".split()

BUILDING_SUFFIX = ["Apartments", "Residency", "Heights", "Towers", "Enclave", "Society", "Villa"]
STREET_SUFFIX = ["Road", "Marg", "Street", "Path", "Lane", "Main Road"]
LOCALITY_SUFFIX = ["Nagar", "Colony", "Vihar", "Enclave", "Extension", "Puram", "Garden"]
LANDMARK_KIND = ["Temple", "School", "Hospital", "Metro Station", "Mall", "Park", "Bus Stand"]
LANDMARK_LEAD = ["Near", "Opposite", "Behind", "Next to", "Beside"]
ORDINAL = {1: "1st", 2: "2nd", 3: "3rd"}

CHANCE = {"locality": 0.75, "street": 0.6, "building": 0.5, "house_no": 0.65, "landmark": 0.35}
CHANCE_LANDMARK_NO_HOUSE_NO = 0.85
CHANCE_FLOOR = 0.6  # only for flats


def name(rng: random.Random) -> str:
    return rng.choice(NAMES)


def make_house_no(rng: random.Random) -> tuple[str, bool]:
    """(text, is_flat). Flats are the only kind that gets a floor."""
    kind = rng.choice(["flat", "flat", "flat", "house", "plot", "hno", "block", "bare"])
    if kind == "flat":
        return f"Flat {rng.randint(1, 999)}", True
    if kind == "house":
        return f"House No. {rng.randint(1, 999)}", False
    if kind == "plot":
        return f"Plot {rng.randint(1, 250)}", False
    if kind == "hno":
        return f"H.No. {rng.randint(1, 99)}/{rng.randint(1, 40)}", False
    if kind == "block":
        return f"{rng.choice('ABCDEFGH')}-{rng.randint(1, 199)}", False
    return f"{rng.randint(1, 999)}/{rng.choice('ABCD')}", False


def make_floor(rng: random.Random) -> str:
    n = rng.randint(0, 9)
    return "Ground Floor" if n == 0 else f"{ORDINAL.get(n, f'{n}th')} Floor"


def make_locality(rng: random.Random) -> str:
    kind = rng.choice(["sector", "nagar", "block", "phase", "village"])
    if kind == "sector":
        return f"Sector {rng.randint(1, 150)}"
    if kind == "nagar":
        return f"{name(rng)} {rng.choice(LOCALITY_SUFFIX)}"
    if kind == "block":
        return f"Block {rng.choice('ABCDEFG')}, {name(rng)} {rng.choice(LOCALITY_SUFFIX)}"
    if kind == "phase":
        return f"{name(rng)} {rng.choice(LOCALITY_SUFFIX)} Phase {rng.randint(1, 4)}"
    return f"Village {name(rng)}pur"


def make_street(rng: random.Random) -> str:
    if rng.random() < 0.2:
        return f"{rng.randint(1, 30)}th Cross Road"
    return f"{name(rng)} {rng.choice(STREET_SUFFIX)}"


def make_landmark(rng: random.Random) -> str:
    return f"{rng.choice(LANDMARK_LEAD)} {name(rng)} {rng.choice(LANDMARK_KIND)}"


def make_location(rng: random.Random, places: list[dict], codes: dict[str, str]) -> dict:
    place = rng.choice(places)
    loc = {
        "city": place["city"],
        "district": place["district"],
        "state": place["state"],
        "pincode": str(rng.randint(int(place["pin_lo"]), int(place["pin_hi"]))),
    }
    has_house_no = rng.random() < CHANCE["house_no"]
    is_flat = False
    if has_house_no:
        loc["house_no"], is_flat = make_house_no(rng)
    if rng.random() < CHANCE["building"]:
        loc["building"] = f"{name(rng)} {rng.choice(BUILDING_SUFFIX)}"
    if is_flat and rng.random() < CHANCE_FLOOR:
        loc["floor"] = make_floor(rng)
    if rng.random() < CHANCE["street"]:
        loc["street"] = make_street(rng)
    if rng.random() < CHANCE["locality"]:
        loc["locality"] = make_locality(rng)
    landmark_chance = CHANCE["landmark"] if has_house_no else CHANCE_LANDMARK_NO_HOUSE_NO
    if rng.random() < landmark_chance:
        loc["landmark"] = make_landmark(rng)
    return loc


def render(loc: dict, style: str, rng: random.Random, codes: dict[str, str]) -> str:
    """Write the location as text. `style` decides order, separators, case and abbreviations."""
    unit = ", ".join(p for p in (loc.get("house_no"), loc.get("floor")) if p)
    lead = [unit, loc.get("building"), loc.get("street"), loc.get("locality")]
    landmark = loc.get("landmark")
    state, pin = loc["state"], loc["pincode"]

    if style == "full":
        parts = [*lead, landmark, loc["city"], loc["district"], f"{state} - {pin}"]
        return ", ".join(p for p in parts if p)
    if style == "compact":
        parts = [*lead, landmark, loc["city"], loc["district"], f"{codes.get(state, state)} {pin}"]
        return ", ".join(p for p in parts if p)
    if style == "pin_first":
        parts = [f"PIN {pin}", *lead, landmark, loc["city"], loc["district"], state]
        return ", ".join(p for p in parts if p)
    # messy: abbreviations, missing commas, odd case
    text = " ".join(p for p in [*lead, landmark, loc["city"], loc["district"], state, pin] if p)
    text = text.replace("Floor", "Fl").replace("Opposite", "Opp").replace("Near", "Nr")
    text = text.replace(" Road", " Rd").replace("Apartments", "Apts")
    return text.lower() if rng.random() < 0.5 else text.upper()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--n", type=int, default=1000, help="how many locations")
    ap.add_argument("--seed", type=int, default=42, help="same seed, same file")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    places = list(csv.DictReader(PLACES.open(encoding="utf-8")))
    codes = {s["name"]: s["code"] for s in json.loads(STATES.read_text(encoding="utf-8"))}
    rng = random.Random(args.seed)
    styles = ["full", "compact", "pin_first", "messy"]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for i in range(args.n):
            loc = make_location(rng, places, codes)
            style = styles[i % len(styles)]
            writer.writerow(
                {"id": f"L{i + 1:05d}", "style": style, "text": render(loc, style, rng, codes)}
                | {k: loc.get(k, "") for k in COLUMNS[3:]}
            )
    print(f"wrote {args.n} locations to {args.out} (seed {args.seed})")


if __name__ == "__main__":
    main()
