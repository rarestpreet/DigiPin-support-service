"""Part 2, step 1: rewrite the rest of the address with commas between its pieces.

People often type "flat 302 3rd fl green valley apts mg road near shiv mandir" with no commas.
The parser works best on text where each piece is its own comma-separated segment, so this step
puts the commas back. This version is rules. The same interface can be filled by a trained
model later (see the `Formatter` protocol), and the rest of the pipeline stays the same.
"""

from __future__ import annotations

import re
from typing import Protocol


class Formatter(Protocol):
    def format(self, text: str) -> str:
        """Return the text rewritten as comma-separated pieces. Must keep every word."""


_UNIT_WORDS = {
    "flat", "house", "plot", "room", "shop", "unit", "office", "h.no", "h.no.", "hno", "no", "no.",
}  # fmt: skip
_NUMBERISH = re.compile(r"^(?:\d+[a-z]?(?:/[a-z0-9]+)?|[a-z]-?\d+[a-z]?|\d+-\d+)$", re.IGNORECASE)
_BARE_UNIT = re.compile(r"^(?:\d+/[a-z0-9]+|[a-z]-\d+[a-z]?|\d+-\d+)$", re.IGNORECASE)
_ORDINAL = re.compile(r"^\d+(?:st|nd|rd|th)$", re.IGNORECASE)
_LANDMARK_LEADS = {"near", "nr", "opp", "opp.", "opposite", "behind", "beside", "adjacent"}
_AREA_WORDS = {"sector", "block", "phase", "village"}  # keyword plus one word
_FLOOR_WORDS = {"floor", "fl", "flr"}
_ENDERS = {  # the word that finishes a name
    "road", "rd", "marg", "street", "st", "lane", "path", "nagar", "colony", "vihar", "enclave",
    "extension", "puram", "garden", "gardens", "society", "apartments", "apartment", "apts",
    "residency", "heights", "towers", "tower", "villa", "villas", "chowk", "market", "bazaar",
    "bazar", "bhawan", "bhavan", "complex", "mandi",
}  # fmt: skip
_LANDMARK_KINDS = {
    "temple", "mandir", "school", "hospital", "mall", "park", "stand", "station", "masjid",
    "gurudwara", "college", "church", "bank", "chowk", "market",
}  # fmt: skip
_KEEP_TOGETHER = {"phase", "block", "extension"}  # "Shanti Nagar Phase 2"


def _word(token: str) -> str:
    return token.lower().strip(".,;:")


class RuleFormatter:
    """Rule-based formatter. Already comma-separated parts are formatted one at a time."""

    def format(self, text: str) -> str:
        segments = [p.strip() for p in re.split(r"[,;|\n]+", text) if p.strip()]
        out: list[str] = []
        for segment in segments:
            words = ["Floor" if _word(t) in {"fl", "flr"} else t for t in segment.split()]
            out.extend(self._split(words))
        return ", ".join(out)

    def _split(self, tokens: list[str]) -> list[str]:
        pieces: list[list[str]] = []
        current: list[str] = []
        pending = 0  # words that must still join the current piece before it may end
        in_landmark = False

        def flush() -> None:
            nonlocal in_landmark
            if current:
                pieces.append(current[:])
                current.clear()
            in_landmark = False

        for i, token in enumerate(tokens):
            w = _word(token)
            nxt = _word(tokens[i + 1]) if i + 1 < len(tokens) else ""
            starts = False
            if pending == 0:
                if w in _UNIT_WORDS and _NUMBERISH.match(nxt.rstrip(",")):
                    starts = True
                    pending = 1
                elif w in _LANDMARK_LEADS or (w == "next" and nxt == "to"):
                    starts = True
                    in_landmark = True
                    pending = 1 if w == "next" else 0
                elif w in _AREA_WORDS and not (current and _word(current[-1]) in _ENDERS):
                    starts = True
                    pending = 1
                elif _ORDINAL.match(w) and nxt in _FLOOR_WORDS:
                    starts = True
                    pending = 1
                elif w == "ground" and nxt in _FLOOR_WORDS:
                    starts = True
                    pending = 1
                elif _BARE_UNIT.match(w) and not current:
                    starts = True
            elif pending > 0:
                pending -= 1
                starts = False
            if starts:
                flush()
                if w in _LANDMARK_LEADS or (w == "next" and nxt == "to"):
                    in_landmark = True
            current.append(token)

            ends = False
            if pending == 0:
                if w in _FLOOR_WORDS:
                    ends = True
                elif _BARE_UNIT.match(w) and len(current) == 1:
                    ends = True
                elif in_landmark:
                    ends = w in _LANDMARK_KINDS
                elif w in _ENDERS and nxt not in _KEEP_TOGETHER:
                    ends = True
                elif current and _word(current[0]) in _UNIT_WORDS and len(current) == 2:
                    ends = True
                elif current and _word(current[0]) in _AREA_WORDS and len(current) == 2:
                    ends = True
            if ends:
                flush()
        flush()
        return [" ".join(p) for p in pieces]
