"""Two-signal evaluation of the feedback records, the calibration report and the gold-set export.

    uv run python scripts/evaluate_feedback.py                       # tiers, 2x2 table, calibration
    uv run python scripts/evaluate_feedback.py --recompute           # re-derive tiers after a threshold change
    uv run python scripts/evaluate_feedback.py --export-gold gold.csv  # trusted examples for training

Reads DATABASE_URL (the same Postgres the service uses). It only reads, except --recompute, which
rewrites the derived columns from the stored raw facts.

Two signals, never mixed up (decision 18):
  * the field verdict judges the parser: did the person keep the fields as they were?
  * the pin error judges the whole pipeline: how far was the system's point from a trusted pin?
Only trusted pins (gold or silver) are used for the pin error, so the set is not made only of the
cases the system got right.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter

from sqlalchemy import select

from lockin_api.config import get_settings
from lockin_api.core import trust
from lockin_api.services import feedback_service
from lockin_api.storage.db import Database
from lockin_api.storage.models import FeedbackRecord

CALIBRATION_TARGET = 400  # decision 18: about 3 percent margin on a 90 percent figure


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x * 100:.1f} %"


def num(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.1f}"


def report(records: list[FeedbackRecord]) -> None:
    done = [r for r in records if r.status == "done"]
    print(f"records: {len(records)} ({len(done)} processed, {len(records) - len(done)} pending)")
    tiers = Counter(r.tier for r in done)
    print("\npin trust tiers (from the pin's own quality only):")
    for tier in (trust.GOLD, trust.SILVER, trust.UNUSABLE):
        print(f"  {tier:9s} {tiers.get(tier, 0)}")

    trusted = [r for r in done if r.tier in trust.TRUSTED and r.error_m is not None]
    errors = [r.error_m for r in trusted]
    print(f"\npin error of the whole pipeline, trusted pins only (n={len(trusted)}):")
    print(
        f"  median {num(trust.percentile(errors, 0.5))} m, p90 {num(trust.percentile(errors, 0.9))} m"
    )
    bands = Counter(trust.error_band(e) for e in errors)
    for name, count in sorted(bands.items()):
        print(f"  {name}: {count}")
    print(
        f"  margin of error on a 90 % figure at this n: {pct(trust.margin_of_error(len(trusted)))}"
    )

    reviewed = [r for r in done if r.fields_right is not None]
    right = sum(1 for r in reviewed if r.fields_right)
    print(f"\nfield verdict, judges the parser alone (n={len(reviewed)}):")
    print(
        f"  all fields kept as parsed: {right} ({pct(right / len(reviewed) if reviewed else None)})"
    )
    wrong = Counter(f for r in reviewed for f in r.wrong_fields)
    for field, count in wrong.most_common():
        print(f"  corrected: {field} x{count}")

    table = Counter(r.blame for r in done if r.blame)
    print("\nfield verdict against pin distance (trusted pins, fields reviewed):")
    print(f"  fields right, point close      success               {table.get('success', 0)}")
    print(f"  fields right, point far        map or geocoder gap   {table.get('map_gap', 0)}")
    print(
        f"  fields wrong, point close      hidden parser error   {table.get('hidden_parser_error', 0)}"
    )
    print(
        f"  fields wrong, point far        best training example {table.get('best_training_example', 0)}"
    )

    checks = Counter()
    for r in done:
        for level, verdict in (r.reverse_check or {}).items():
            if level != "error":
                checks[(level, verdict)] += 1
    if checks:
        print("\nreverse-geocode cross-check of state, district and city (trusted pins):")
        for (level, verdict), count in sorted(checks.items()):
            print(f"  {level}: {verdict} x{count}")

    cal = [r for r in done if r.purpose == "calibration"]
    pairs = [
        (r.accuracy_m, r.device_gap_m)
        for r in cal
        if r.dragged and r.accuracy_m is not None and r.device_gap_m is not None
    ]
    print(
        f"\ncalibration set: {len(cal)} records, {len(pairs)} with a device reading and a dragged pin"
    )
    print(f"  target {CALIBRATION_TARGET}, progress {len(pairs) / CALIBRATION_TARGET * 100:.0f} %")
    if pairs:
        print("  real device error against reported accuracy:")
        for b in trust.calibration_buckets(pairs):
            print(
                f"   {b['bucket']:>16}  n={b['n']:<4} median gap {num(b['median_gap_m'])} m, "
                f"p90 {num(b['p90_gap_m'])} m, gap within reported {pct(b['within_reported'])}"
            )
    else:
        print("  none yet: collect addresses on purpose (dragged pins, purpose=calibration)")


def export_gold(records: list[FeedbackRecord], path: str) -> None:
    """Gold pins with reviewed fields. The parser's own unconfirmed output is never exported."""
    rows = [
        r
        for r in records
        if r.status == "done" and r.tier == trust.GOLD and r.fields_right is not None
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "split", "input_text", "fields_json", "latitude", "longitude", "blame"])
        for r in rows:
            split = "holdout" if trust.is_holdout(r.id) else "train"
            w.writerow(
                [
                    r.id,
                    split,
                    r.input_text,
                    json.dumps(r.corrected_fields, ensure_ascii=False),
                    r.final_latitude,
                    r.final_longitude,
                    r.blame or "",
                ]
            )
    held = sum(1 for r in rows if trust.is_holdout(r.id))
    print(f"exported {len(rows)} gold records to {path} ({held} held out of training)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--recompute", action="store_true", help="re-derive tiers from the raw facts")
    ap.add_argument("--export-gold", metavar="CSV", help="write the gold set for training")
    args = ap.parse_args()

    url = get_settings().database_url
    if not url:
        sys.exit("DATABASE_URL is not set")
    db = Database(url)
    if args.recompute:
        with db.session() as s:
            print(f"recomputed {feedback_service.recompute_all(s)} records")
    with db.session() as s:
        records = list(s.scalars(select(FeedbackRecord)))
    report(records)
    if args.export_gold:
        export_gold(records, args.export_gold)


if __name__ == "__main__":
    main()
