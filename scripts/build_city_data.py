"""Build core/data/cities.json from the Local Government Directory municipal directory CSV.

Usage: uv run python scripts/build_city_data.py <municipal-directory.csv>

The CSV is untrusted data: it is only read with the csv module, never executed. Source:
https://github.com/planemad/india-local-government-directory (municipal-directory.csv), a dump of
lgdirectory.gov.in published under the Government Open Data Licence - India. The file has one row
per village, so rows are collapsed to unique (state, district, urban local body).
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src/lockin_api/core/data/cities.json"
PARENS = re.compile(r"\s*\(.*?\)\s*")


def main(path: str) -> None:
    seen: set[tuple[str, str, str]] = set()
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            name = PARENS.sub(" ", row["Localbody Name"]).strip().title()
            state = row["State Name"].strip().title().replace(" And ", " and ").removeprefix("The ")
            district = row["District Name"].strip().title()
            if name:
                seen.add((state, district, name))
    cities = [{"n": n, "s": s, "d": d} for s, d, n in sorted(seen)]
    OUT.write_text(json.dumps(cities, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(cities)} urban local bodies -> {OUT}")


if __name__ == "__main__":
    main(sys.argv[1])
