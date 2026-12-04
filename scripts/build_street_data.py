"""Build a small list of street and place names for one city from OpenStreetMap (F29).

Data is © OpenStreetMap contributors, ODbL 1.0. Anything built from it must keep that
attribution, and a published database derived from it must stay under ODbL.

Usage:
    uv run python scripts/build_street_data.py noida 28.56,77.34,28.64,77.42
    uv run python scripts/build_street_data.py noida --input saved_overpass.json

The Overpass server is shared and often busy: this retries with a wait and sends one
query per run. The downloaded JSON is data, only parsed, never executed.
Output: data/streets/<city>.json  (names the parser's keyword rules do NOT already catch).
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from lockin_api.core.address.parser import _LOCALITY, _STREET  # noqa: E402

URL = "https://overpass-api.de/api/interpreter"
UA = "lockin-research/0.1"


def fetch(bbox: str) -> dict:
    query = f'[out:json][timeout:60];(way["highway"]["name"]({bbox}););out tags;'
    body = urllib.parse.urlencode({"data": query}).encode()
    for wait in (0, 20, 60, 120):
        time.sleep(wait)
        try:
            req = urllib.request.Request(URL, data=body, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as resp:
                return json.loads(resp.read())
        except Exception as exc:  # busy server returns 429/502/504 or an HTML page
            print(f"retry after error: {type(exc).__name__}", file=sys.stderr)
    raise SystemExit("Overpass stayed busy; try again later")


def main() -> None:
    city = sys.argv[1]
    if sys.argv[2] == "--input":
        data = json.loads(Path(sys.argv[3]).read_text())
    else:
        data = fetch(sys.argv[2])
    names = {e["tags"]["name"].strip() for e in data["elements"] if "name" in e.get("tags", {})}
    names = {re.sub(r"\s+", " ", n) for n in names if 3 <= len(n) <= 80}
    caught = {n for n in names if _STREET.search(n) or _LOCALITY.search(n)}
    extra = sorted(names - caught)
    out = Path("data/streets")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{city}.json").write_text(
        json.dumps(
            {"city": city, "attribution": "© OpenStreetMap contributors (ODbL 1.0)", "names": extra},
            ensure_ascii=False,
            indent=1,
        )
    )
    print(f"{len(names)} names, {len(caught)} already caught by keywords, {len(extra)} kept")


main()
