"""Evaluation run (F18, T-019): per-field precision, recall and F1, and pin error in metres.

    uv run --with pandas python scripts/evaluate.py                    # synthetic set + real set
    uv run --with pandas python scripts/evaluate.py --include-draft    # also real rows still draft
    uv run --with pandas python scripts/evaluate.py --offline          # no geocoder calls

Two datasets, always reported separately:
  * synthetic (data/synthetic/locations.csv): fields only. The rows are invented, they have no
    reference coordinates, so pin error cannot be measured on them.
  * real (data/eval/addresses.csv): fields and pin error. Only rows with status verified count.
    Draft rows are used only with --include-draft and are labelled DRAFT, never for reporting.

Pin error is the distance between the point the service returns and the reference coordinate,
using the real geocoder (Nominatim by default, 1 request per second, cached on disk). Failures
are listed, not hidden. The result is written to data/eval/results/ with the date, commit,
parser version and geocoder, so a number can always be traced back.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_parser import DATA, FIELDS, make_splits, predict, score  # noqa: E402

from lockin_api import __version__  # noqa: E402
from lockin_api.config import get_settings  # noqa: E402
from lockin_api.core import trust  # noqa: E402
from lockin_api.core.errors import DomainError  # noqa: E402
from lockin_api.main import build_geocoder  # noqa: E402
from lockin_api.providers.base import GeoBox, GeocodeCandidate, ReverseResult  # noqa: E402
from lockin_api.services.address_service import resolve_address  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "data" / "eval" / "addresses.csv"
RESULTS = ROOT / "data" / "eval" / "results"
CACHE = ROOT / "data" / "eval" / ".geocode_cache.json"


class DiskCachedGeocoder:
    """Wraps a geocoder so a re-run does not call the public server again."""

    def __init__(self, inner, path: Path) -> None:
        self._inner, self._path = inner, path
        self._data: dict[str, object] = json.loads(path.read_text()) if path.exists() else {}
        self.calls = 0

    def _save(self) -> None:
        self._path.write_text(json.dumps(self._data))

    def geocode(self, query: str, bounds: GeoBox | None = None) -> list[GeocodeCandidate]:
        key = "g|" + query + "|" + (json.dumps(asdict(bounds)) if bounds else "")
        if key not in self._data:
            self.calls += 1
            self._data[key] = [asdict(c) for c in self._inner.geocode(query, bounds)]
            self._save()
        return [GeocodeCandidate(**c) for c in self._data[key]]  # type: ignore[arg-type]

    def reverse(self, latitude: float, longitude: float) -> ReverseResult | None:
        key = f"r|{latitude:.5f}|{longitude:.5f}"
        if key not in self._data:
            self.calls += 1
            found = self._inner.reverse(latitude, longitude)
            self._data[key] = asdict(found) if found else None
            self._save()
        value = self._data[key]
        return ReverseResult(**value) if value else None  # type: ignore[arg-type]


def git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
        )
        dirty = subprocess.run(
            ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip()
        return out.stdout.strip() + (" (uncommitted changes)" if dirty else "")
    except OSError:
        return "unknown"


def field_table(df: pd.DataFrame) -> dict:
    table = score(df, predict(df)).round(4)
    return json.loads(table.to_json(orient="index"))


def print_fields(title: str, table: dict) -> None:
    print(f"\n{title}")
    print(
        pd.DataFrame(table)
        .T[["present", "tp", "fp", "fn", "precision", "recall", "f1"]]
        .to_string()
    )


def synthetic_section(seed: int) -> dict:
    df = pd.read_csv(DATA, dtype=str, keep_default_na=False)
    df["split"] = make_splits(df, seed)
    # the test split stays closed: tuning on it would make the number meaningless
    out = {"rows": len(df), "note": "generated rows have no reference coordinates, no pin error"}
    for name in ("train", "validation"):
        part = df[df["split"] == name]
        out[name] = {"rows": len(part), "fields": field_table(part)}
        print_fields(f"synthetic {name}: {len(part)} rows (fields only)", out[name]["fields"])
    return out


def real_section(offline: bool, include_draft: bool) -> dict:
    rows = list(csv.DictReader(REAL.open(encoding="utf-8")))
    wanted = {"verified"} | ({"draft"} if include_draft else set())
    use = [r for r in rows if r["status"] in wanted and r["latitude"] and r["longitude"]]
    verified = sum(1 for r in rows if r["status"] == "verified")
    out: dict = {
        "rows_in_file": len(rows),
        "verified_rows": verified,
        "rows_used": len(use),
        "includes_draft": include_draft,
    }
    if not use:
        out["note"] = "no verified real rows yet: nothing to report (see data/eval/README.md)"
        print("\nreal set: no verified rows yet, so there is nothing honest to report.")
        return out
    label = "DRAFT, not for reporting" if include_draft and verified < len(use) else "verified"
    out["label"] = label
    df = pd.DataFrame(use).rename(columns={"address": "text", "unit": "house_no"})
    out["fields"] = field_table(df)
    print_fields(f"real set ({label}): {len(df)} rows", out["fields"])
    if offline:
        out["pin_error"] = "skipped (--offline)"
        return out

    settings = get_settings()
    geocoder = DiskCachedGeocoder(build_geocoder(settings), CACHE)
    errors: list[float] = []
    failures: list[dict] = []
    levels: dict[str, int] = {}
    for r in use:
        try:
            result = resolve_address(r["address"], geocoder)
        except DomainError as exc:
            failures.append({"id": r["id"], "address": r["address"], "reason": exc.code})
            continue
        err = trust.distance_m(
            result.point.latitude,
            result.point.longitude,
            float(r["latitude"]),
            float(r["longitude"]),
        )
        errors.append(err)
        levels[result.geocode.match_level] = levels.get(result.geocode.match_level, 0) + 1
        if err > trust.BANDS_M[1]:
            failures.append(
                {
                    "id": r["id"],
                    "address": r["address"],
                    "reason": f"{err:.0f} m away",
                    "match_level": result.geocode.match_level,
                }
            )
    out["pin_error"] = {
        "resolved": len(errors),
        "failed_to_resolve": sum(1 for f in failures if f["reason"].isupper()),
        "median_m": trust.percentile(errors, 0.5),
        "p90_m": trust.percentile(errors, 0.9),
        "within_20_m": sum(e <= 20 for e in errors),
        "within_50_m": sum(e <= 50 for e in errors),
        "match_levels": levels,
        "geocoder_calls_this_run": geocoder.calls,
    }
    out["failures"] = failures
    pe = out["pin_error"]
    print(
        f"\npin error ({label}): resolved {pe['resolved']} of {len(use)}, median {pe['median_m']} m, "
        f"p90 {pe['p90_m']} m, within 20 m {pe['within_20_m']}, within 50 m {pe['within_50_m']}"
    )
    for f in failures:
        print("  not close or not found:", f)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--offline", action="store_true", help="skip every geocoder call")
    ap.add_argument("--include-draft", action="store_true", help="also use real rows still draft")
    args = ap.parse_args()

    settings = get_settings()
    report = {
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": git_commit(),
        "parser_version": __version__,
        "geocoder": settings.geocoder_provider,
        "seed": args.seed,
        "synthetic": synthetic_section(args.seed),
        "real": real_section(args.offline, args.include_draft),
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / (datetime.now(UTC).strftime("%Y-%m-%d-%H%M") + ".json")
    path.write_text(json.dumps(report, indent=2, default=str))
    print(f"\nwritten: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
