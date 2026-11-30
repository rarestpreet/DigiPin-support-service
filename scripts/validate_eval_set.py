"""Validate data/eval/addresses.csv: columns, field formats, coordinates, privacy, duplicates.

Usage: uv run python scripts/validate_eval_set.py [path] [--strict]
--strict also fails when there are fewer than 300 verified rows.
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

from digipin_api.core import digipin
from digipin_api.core.address.reference import load_reference, norm
from digipin_api.core.errors import CoordinatesOutOfBounds

COLUMNS = [
    "id",
    "address",
    "unit",
    "floor",
    "street",
    "locality",
    "landmark",
    "city",
    "district",
    "state",
    "pincode",
    "latitude",
    "longitude",
    "coord_source",
    "labelled_by",
    "verified_by",
    "status",
    "notes",
]
PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
FLOORS = {"0", "top", "basement"} | {str(n) for n in range(1, 60)}
TARGET = 300
DEFAULT = Path(__file__).resolve().parent.parent / "data" / "eval" / "addresses.csv"


def check_row(row: dict[str, str], ref) -> list[str]:
    problems = []
    if not row["address"].strip():
        problems.append("address is empty")
    text = " ".join([row["address"], row["notes"]])
    if PHONE.search(text):
        problems.append("looks like a phone number")
    if EMAIL.search(text):
        problems.append("looks like an email address")
    if row["state"] and norm(row["state"]) not in ref.states:
        problems.append(f"unknown state {row['state']!r} (use the full official name)")
    if row["pincode"] and not re.fullmatch(r"[1-8]\d{5}", row["pincode"]):
        problems.append("pincode must be 6 digits starting 1-8")
    if row["floor"] and row["floor"] not in FLOORS:
        problems.append("floor must be a number, 0, top or basement")
    for word in ("flat", "near", "opp"):
        if re.match(rf"\s*{word}\b", row["unit"] if word == "flat" else row["landmark"], re.I):
            problems.append(f"remove the word {word!r} from the label")
    try:
        digipin.encode(float(row["latitude"]), float(row["longitude"]))
    except (ValueError, CoordinatesOutOfBounds):
        problems.append("latitude and longitude must be numbers inside India's DIGIPIN box")
    if not row["coord_source"].strip():
        problems.append("coord_source is empty")
    if row["status"] not in ("draft", "verified"):
        problems.append("status must be draft or verified")
    if row["status"] == "verified":
        if not row["verified_by"].strip() or not row["labelled_by"].strip():
            problems.append("verified rows need labelled_by and verified_by")
        elif row["verified_by"].strip().casefold() == row["labelled_by"].strip().casefold():
            problems.append("verified_by must be a different person from labelled_by")
    return problems


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    strict = "--strict" in sys.argv
    path = Path(args[0]) if args else DEFAULT
    ref = load_reference()
    failures = 0
    seen: set[str] = set()
    verified = 0
    states: dict[str, int] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != COLUMNS:
            print(f"columns must be exactly: {','.join(COLUMNS)}")
            return 1
        rows = list(reader)
    for row in rows:
        key = norm(row["address"])
        problems = check_row(row, ref)
        if key in seen:
            problems.append("duplicate address")
        seen.add(key)
        for problem in problems:
            failures += 1
            print(f"row {row['id']}: {problem}")
        if row["status"] == "verified" and not problems:
            verified += 1
        if row["state"]:
            states[row["state"]] = states.get(row["state"], 0) + 1
    print(f"\n{len(rows)} rows, {verified} verified and valid, target {TARGET}")
    print(f"states covered: {len(states)} {dict(sorted(states.items()))}")
    if failures:
        print(f"{failures} problem(s) found")
        return 1
    if strict and verified < TARGET:
        print(f"--strict: only {verified} verified rows, need {TARGET}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
