"""Learning exercise: split the synthetic locations 80/10/10 and score the rule-based parser.

Needs pandas, which is not a project dependency, so run it with:

    uv run --with pandas python scripts/evaluate_parser.py            # train and validation only
    uv run --with pandas python scripts/evaluate_parser.py --final    # also the test split, once

The test split is hidden unless you pass --final. That is the whole point of a test set: you
look at train and validation while you improve the parser, and open the test set once, at the
end, to report a number nobody has tuned against.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

from digipin_api.core.address import parse_address, parse_with_lookup

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "synthetic" / "locations.csv"
SPLITS = ROOT / "data" / "synthetic" / "splits.csv"

FIELDS = ["unit", "floor", "street", "locality", "landmark", "city", "district", "state", "pincode"]
GOLD_COLUMN = {"unit": "house_no"}  # the CSV calls the unit "house_no"
LANDMARK_LEADS = ("near ", "opposite ", "behind ", "next to ", "beside ", "nr ", "opp ")
UNIT_LEADS = ("flat ", "house no. ", "plot ", "h.no. ")


def make_splits(df: pd.DataFrame, seed: int) -> pd.Series:
    """80/10/10 split, done inside each writing style so every split has every style."""
    labels = pd.Series(index=df.index, dtype="object")
    for _, group in df.groupby("style"):
        shuffled = group.sample(frac=1, random_state=seed)  # same seed, same shuffle
        n = len(shuffled)
        cut_train, cut_val = int(n * 0.8), int(n * 0.9)
        labels[shuffled.index[:cut_train]] = "train"
        labels[shuffled.index[cut_train:cut_val]] = "validation"
        labels[shuffled.index[cut_val:]] = "test"
    return labels


def strip_leads(text: str, leads: tuple[str, ...]) -> str:
    for lead in leads:
        text = text.removeprefix(lead)
    return text


def normalise_gold(field: str, value: str) -> str:
    """Write the CSV's answer the way the parser writes it, so equal things compare equal."""
    value = value.strip().lower()
    if field == "unit":
        return strip_leads(value, UNIT_LEADS)
    if field == "floor":
        if not value:
            return ""
        return "0" if value.startswith("ground") else re.match(r"\d+", value).group()
    if field == "landmark":
        return strip_leads(value, LANDMARK_LEADS)
    return value


def normalise_predicted(field: str, value: str | None) -> str:
    value = (value or "").strip().lower()
    return strip_leads(value, LANDMARK_LEADS) if field == "landmark" else value


def predict(df: pd.DataFrame, parse=parse_with_lookup) -> pd.DataFrame:
    """Run the parser on every row. Returns one column per field with what the parser found."""
    rows = []
    for text in df["text"]:
        parsed = parse(text)
        rows.append({f: normalise_predicted(f, parsed.value(f)) for f in FIELDS})
    return pd.DataFrame(rows, index=df.index)


def score(df: pd.DataFrame, predicted: pd.DataFrame) -> pd.DataFrame:
    """Precision, recall and F1 per field.

    tp: the parser gave a value and it is right
    fp: the parser gave a value and it is wrong or should have been empty
    fn: there was a value to find and the parser gave nothing or something wrong
    A wrong value counts as both a false positive and a false negative.
    """
    out = []
    for field in FIELDS:
        column = df[GOLD_COLUMN.get(field, field)].fillna("")
        gold = pd.Series([normalise_gold(field, v) for v in column], index=df.index)
        pred = predicted[field]
        tp = int(((pred != "") & (pred == gold)).sum())
        fp = int(((pred != "") & (pred != gold)).sum())
        fn = int(((gold != "") & (pred != gold)).sum())
        precision = tp / (tp + fp) if tp + fp else float("nan")
        recall = tp / (tp + fn) if tp + fn else float("nan")
        f1 = 2 * precision * recall / (precision + recall) if tp else 0.0
        out.append(
            {"field": field, "present": int((gold != "").sum()), "tp": tp, "fp": fp, "fn": fn}
            | {"precision": precision, "recall": recall, "f1": f1}
        )
    return pd.DataFrame(out).set_index("field")


def show(name: str, df: pd.DataFrame, parse=parse_with_lookup) -> None:
    predicted = predict(df, parse)
    print(f"\n=== {name}: {len(df)} rows ===")
    print(score(df, predicted).round(3).to_string())
    by_style = {}
    for style, part in df.groupby("style"):
        table = score(part, predicted.loc[part.index])
        by_style[style] = table["f1"]
    print(f"\nF1 per field and writing style ({name})")
    print(pd.DataFrame(by_style).round(2).to_string())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--rules-only", action="store_true", help="score the old parser, no lookup")
    ap.add_argument("--final", action="store_true", help="also score the test split (once!)")
    args = ap.parse_args()

    df = pd.read_csv(DATA, dtype=str, keep_default_na=False)
    df["split"] = make_splits(df, args.seed)
    df[["id", "split"]].to_csv(SPLITS, index=False)
    print(df["split"].value_counts().to_string())
    print("\nrows per split and style:")
    print(pd.crosstab(df["style"], df["split"]).to_string())

    parse = parse_address if args.rules_only else parse_with_lookup
    show("train", df[df["split"] == "train"], parse)
    show("validation", df[df["split"] == "validation"], parse)
    if args.final:
        show("TEST (report this once, do not tune on it)", df[df["split"] == "test"], parse)
    else:
        print("\n(test split not scored; pass --final when you are done tuning)")


if __name__ == "__main__":
    main()
