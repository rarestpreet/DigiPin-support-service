"""Pin trust tiers and the two-signal evaluation (decision 18, T-037). Pure: no I/O.

Trust depends only on the quality of the pin the person gave us: were they at the address, how
accurate was the device reading, and did they drag the pin to the exact spot. It never depends on
how close the system's own answer was, otherwise the trusted set would hold only the cases the
system already got right.

The thresholds are the team's first guesses. They are tuned from the calibration set (F37) with
`calibration_buckets`. Records store raw facts, so tiers can be recomputed after a change.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterable, Sequence

GOLD_ACCURACY_M = 30.0  # at the address and this accurate, or dragged: gold
SILVER_ACCURACY_M = 100.0  # at the address, not dragged, this accurate: silver
SMALL_ERROR_M = 50.0  # a pipeline result this close to a trusted pin counts as close
BANDS_M = (20.0, 50.0)  # reported as result bands, they never decide trust
HOLDOUT_FRACTION = 0.2  # share of the gold set kept out of training

GOLD, SILVER, UNUSABLE = "gold", "silver", "unusable"
TRUSTED = (GOLD, SILVER)

CAL_BUCKETS_M = (10.0, 30.0, 100.0, 1000.0)  # upper edges, the last bucket is "over 1 km"


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 6_371_000 * 2 * math.asin(math.sqrt(a))


def pin_tier(at_address: bool, accuracy_m: float | None, dragged: bool) -> str:
    """gold, silver or unusable, from the pin's own quality only."""
    if not at_address:
        return UNUSABLE
    if dragged or (accuracy_m is not None and accuracy_m <= GOLD_ACCURACY_M):
        return GOLD
    if accuracy_m is not None and accuracy_m <= SILVER_ACCURACY_M:
        return SILVER
    return UNUSABLE


def error_band(error_m: float) -> str:
    low, high = BANDS_M
    if error_m <= low:
        return f"within {low:g} m"
    if error_m <= high:
        return f"within {high:g} m"
    return f"over {high:g} m"


def blame(tier: str, fields_right: bool | None, error_m: float | None) -> str | None:
    """The 2x2 table of field verdict against distance, for trusted pins only.

    success: fields right and the point is close.
    map_gap: fields right but the point is far, so the map or geocoder is at fault, not the parser.
    hidden_parser_error: fields wrong but the point is close, distance alone would have missed it.
    best_training_example: fields wrong and the point is far.
    None when the pin is not trusted or the person did not review the fields.
    """
    if tier not in TRUSTED or fields_right is None or error_m is None:
        return None
    close = error_m <= SMALL_ERROR_M
    if fields_right:
        return "success" if close else "map_gap"
    return "hidden_parser_error" if close else "best_training_example"


def is_holdout(record_id: str, fraction: float = HOLDOUT_FRACTION) -> bool:
    """A stable choice from the id, so the same record is always in or out of training."""
    digest = hashlib.sha256(record_id.encode()).digest()
    return int.from_bytes(digest[:4], "big") / 2**32 < fraction


def percentile(values: Sequence[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def margin_of_error(n: int, p: float = 0.9) -> float | None:
    """95 percent margin on an accuracy figure p measured on n examples (normal approximation)."""
    if n <= 0:
        return None
    return 1.96 * math.sqrt(p * (1 - p) / n)


def calibration_buckets(rows: Iterable[tuple[float, float]]) -> list[dict]:
    """Device error against reported accuracy.

    rows are (reported accuracy in m, gap in m between the raw device point and the dragged pin).
    For each accuracy bucket: how many, median and 90th percentile of the real gap, and the share
    of readings whose real gap stayed within the reported accuracy (does the device tell the
    truth about itself?).
    """
    edges = (0.0, *CAL_BUCKETS_M, math.inf)
    buckets: list[list[tuple[float, float]]] = [[] for _ in range(len(edges) - 1)]
    for accuracy, gap in rows:
        for i in range(len(edges) - 1):
            if edges[i] < accuracy <= edges[i + 1] or (i == 0 and accuracy == 0):
                buckets[i].append((accuracy, gap))
                break
    out = []
    for i, items in enumerate(buckets):
        high = edges[i + 1]
        gaps = [g for _, g in items]
        out.append(
            {
                "bucket": f"{edges[i]:g} to {high:g} m"
                if high != math.inf
                else f"over {edges[i]:g} m",
                "n": len(items),
                "median_gap_m": percentile(gaps, 0.5),
                "p90_gap_m": percentile(gaps, 0.9),
                "within_reported": (
                    sum(1 for a, g in items if g <= a) / len(items) if items else None
                ),
            }
        )
    return out
