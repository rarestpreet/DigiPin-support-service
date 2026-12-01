"""Build src/digipin_api/core/data/pincodes.json.gz from the India Post PIN code directory CSV.

The CSV is the "All India Pincode Directory" (Department of Posts, data.gov.in, Government Open
Data Licence - India). Download it yourself, put it anywhere, and run:

    uv run python scripts/build_pincode_data.py /path/to/pincode.csv

The CSV is read as data only. Output per PIN code: state, district (spelled as in our district
list when it matches), a centre point and radius from the post offices that have coordinates,
the post office names (locality hints), and head-office names (city hints).
"""

from __future__ import annotations

import csv
import difflib
import gzip
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

from digipin_api.core.address.reference import load_reference, norm

OUT = Path(__file__).resolve().parents[1] / "src/digipin_api/core/data/pincodes.json.gz"
SUFFIX = re.compile(r"\s*\b(?:b\.?\s?o|s\.?\s?o|h\.?\s?o|gpo|g\.p\.o)\b\.?\s*$", re.IGNORECASE)
INDIA = (6.0, 37.5, 68.0, 98.0)  # lat min, lat max, lon min, lon max: drops obviously bad points
MAX_OFFICES = 40
MIN_RADIUS_KM, MAX_RADIUS_KM = 2.0, 40.0
FAR_FROM_DISTRICT_KM = 150.0  # a PIN centre this far from its district median is a data error
DISTRICT_RADIUS_KM = (15.0, 80.0)


def km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 6371 * 2 * math.asin(math.sqrt(a))


def stem(office: str) -> str:
    return re.sub(r"\s+", " ", SUFFIX.sub("", office.strip())).strip()


def title(text: str) -> str:
    return " ".join(
        w.lower() if w.lower() in {"and", "of"} else w.capitalize() for w in text.split()
    )


def centre(points: list[tuple[float, float]]) -> tuple[float, float, float] | None:
    if not points:
        return None
    lat = statistics.median(p[0] for p in points)
    lon = statistics.median(p[1] for p in points)
    near = [p for p in points if km(lat, lon, *p) <= MAX_RADIUS_KM]  # drop far-off wrong points
    if not near:
        return None
    lat = statistics.median(p[0] for p in near)
    lon = statistics.median(p[1] for p in near)
    radius = max(km(lat, lon, *p) for p in near)
    return lat, lon, min(max(radius, MIN_RADIUS_KM), MAX_RADIUS_KM)


def fix_far_centres(pins: dict[str, dict]) -> None:
    """The directory's coordinates are noisy (some offices sit hundreds of km from their PIN).

    A PIN centre far from the median of its district is replaced by the district centre with a
    wider radius, and marked "a": "district" so callers know it is a coarse area.
    """
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for e in pins.values():
        if "lat" in e:
            groups[(e["s"], e["d"])].append(e)
    replaced = 0
    for entries in groups.values():
        if len(entries) < 3:
            continue
        lat = statistics.median(e["lat"] for e in entries)
        lon = statistics.median(e["lon"] for e in entries)
        near = [e for e in entries if km(lat, lon, e["lat"], e["lon"]) <= FAR_FROM_DISTRICT_KM]
        if not near:
            continue
        lat = statistics.median(e["lat"] for e in near)
        lon = statistics.median(e["lon"] for e in near)
        dists = sorted(km(lat, lon, e["lat"], e["lon"]) for e in near)
        wide = min(
            max(dists[int(len(dists) * 0.9) - 1], DISTRICT_RADIUS_KM[0]), DISTRICT_RADIUS_KM[1]
        )
        for e in entries:
            if km(lat, lon, e["lat"], e["lon"]) > FAR_FROM_DISTRICT_KM:
                e.update({"lat": round(lat, 5), "lon": round(lon, 5), "r": round(wide, 1)})
                e["a"] = "district"
                replaced += 1
    print(f"{replaced} PIN centres were far from their district and were replaced")


def main(csv_path: str) -> None:
    ref = load_reference()
    district_names = {key: name for key, (name, _states) in ref.districts.items()}
    rows = list(csv.DictReader(Path(csv_path).open(encoding="utf-8")))

    by_pin: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if re.fullmatch(r"[1-9]\d{5}", r["Pincode"]) and not re.search(
            r"\btest\b", r["OfficeName"], re.IGNORECASE
        ):  # the directory contains a "TEST OFFICE" row for PIN 999999
            by_pin[r["Pincode"]].append(r)

    pins: dict[str, dict] = {}
    cities: Counter[str] = Counter()
    unmatched: Counter[str] = Counter()
    for pin, group in sorted(by_pin.items()):
        state_raw = Counter(r["StateName"] for r in group).most_common(1)[0][0]
        state = ref.states.get(norm(state_raw).removeprefix("the "))
        if not state:
            print("unknown state", state_raw, file=sys.stderr)
            continue
        district_raw = Counter(r["District"] for r in group).most_common(1)[0][0]
        district = district_names.get(norm(district_raw))
        if not district:  # spelling differs: take the closest district of the same state
            own = [n for k, (n, owners) in ref.districts.items() if state in owners]
            close = difflib.get_close_matches(title(district_raw), own, n=1, cutoff=0.82)
            district = close[0] if close else title(district_raw)
            if not close:
                unmatched[f"{district_raw} ({state})"] += 1

        points = []
        for r in group:
            try:
                lat, lon = float(r["Latitude"]), float(r["Longitude"])
            except ValueError:
                continue
            if INDIA[0] <= lat <= INDIA[1] and INDIA[2] <= lon <= INDIA[3]:
                points.append((lat, lon))
        spot = centre(points)

        offices = sorted({stem(r["OfficeName"]) for r in group if r["OfficeType"] != "BO"})
        offices += sorted({stem(r["OfficeName"]) for r in group if r["OfficeType"] == "BO"})
        head = sorted({stem(r["OfficeName"]) for r in group if r["OfficeType"] == "HO"})
        for h in head:
            cities[h] += 1
        entry = {"s": state, "d": district, "o": offices[:MAX_OFFICES], "h": head}
        if spot:
            entry |= {"lat": round(spot[0], 5), "lon": round(spot[1], 5), "r": round(spot[2], 1)}
        pins[pin] = entry

    fix_far_centres(pins)
    payload = {
        "source": "All India Pincode Directory, Department of Posts (data.gov.in), GODL-India",
        "pins": pins,
        "head_offices": sorted(cities),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUT, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    with_point = sum(1 for e in pins.values() if "lat" in e)
    print(f"{len(pins)} PIN codes, {with_point} with a centre point, {len(cities)} head offices")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.2f} MB)")
    print(f"{sum(unmatched.values())} PIN codes use a district name not in our list; top:")
    for name, n in unmatched.most_common(25):
        print(f"  {n:4d}  {name}")


if __name__ == "__main__":
    main(sys.argv[1])
