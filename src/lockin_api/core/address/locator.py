"""Part 1 of an address: PIN code, state, district and city, found by lookup and fuzzy search.

These four need no language understanding. The PIN code is looked up in the India Post directory,
the others are matched against official names (exact first, then spelling-tolerant), and
whatever is missing is filled in from the PIN code. Everything that is left over (the other
part of the address) is returned as `remainder` for the formatter and parser.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from lockin_api.core.address.gazetteer import Gazetteer, PinInfo, load_gazetteer
from lockin_api.core.address.models import FieldValue
from lockin_api.core.address.reference import norm

_PIN = re.compile(r"(?<!\d)([1-9]\d{2})[\s-]?(\d{3})(?!\d)")
_TOKEN = re.compile(r"[^\s,;|]+")
_PIN_LABELS = {"pin", "pincode", "zip", "code", "pin code"}
MAX_WORDS = 5
# A place name followed by one of these is part of a longer name ("Hyderabad Colony").
_CONTINUES = {
    "colony", "nagar", "vihar", "enclave", "extension", "road", "rd", "marg", "street", "st",
    "lane", "path", "chowk", "market", "bazaar", "public", "school", "college", "hospital",
    "university", "airport", "metro", "station", "mandir", "temple", "mall", "park", "gate",
    "bus", "stand", "garden", "puram", "society", "apartments", "residency", "towers", "heights",
}  # fmt: skip


@dataclass
class Located:
    """What part 1 found. Values are None when not found and not derivable from the PIN code."""

    pincode: FieldValue | None = None
    state: FieldValue | None = None
    district: FieldValue | None = None
    city: FieldValue | None = None
    remainder: str = ""  # the text with the four fields taken out, for part 2
    pin_info: PinInfo | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class _Tok:
    start: int
    end: int
    key: str  # normalised, may be empty for punctuation only


def _tokens(text: str) -> list[_Tok]:
    return [_Tok(m.start(), m.end(), norm(m.group())) for m in _TOKEN.finditer(text)]


def _windows(toks: list[_Tok]):
    """Every run of 1 to MAX_WORDS non-empty tokens: (first index, last index, phrase)."""
    for i in range(len(toks)):
        words: list[str] = []
        for j in range(i, min(i + MAX_WORDS, len(toks))):
            if not toks[j].key:
                break
            words.append(toks[j].key)
            yield i, j, " ".join(words)


def _continues(toks: list[_Tok], last: int) -> bool:
    return last + 1 < len(toks) and toks[last + 1].key in _CONTINUES


def _fuzzy(phrase: str, keys: tuple[str, ...], cutoff: float) -> str | None:
    if len(phrase) < 6 or phrase.isdigit():
        return None
    close = difflib.get_close_matches(phrase, keys, n=1, cutoff=cutoff)
    return close[0] if close and close[0][0] == phrase[0] else None


Match = tuple[int, int, str, float]  # first token, last token, matched key, confidence


def _find(
    toks: list[_Tok], index: dict, keys: tuple[str, ...], taken: set[int], cutoff: float
) -> list[Match]:
    """Exact matches (longest first, then last in the text first), then fuzzy if none."""
    exact: list[Match] = []
    for i, j, phrase in _windows(toks):
        if phrase in index and not _continues(toks, j) and not taken & set(range(i, j + 1)):
            exact.append((i, j, phrase, 0.95))
    if exact:
        return sorted(exact, key=lambda m: (m[1] - m[0], m[1]), reverse=True)
    fuzzy: list[Match] = []
    for i, j, phrase in _windows(toks):
        if j - i >= 3 or taken & set(range(i, j + 1)) or _continues(toks, j):
            continue
        hit = _fuzzy(phrase, keys, cutoff)
        if hit:
            fuzzy.append((i, j, hit, 0.7))
    return sorted(fuzzy, key=lambda m: (m[1] - m[0], m[1]), reverse=True)


def _last(matches: list[Match]) -> Match | None:
    """Among matches the most words wins, ties go to the one nearest the end of the text."""
    return matches[0] if matches else None


def _same_place(a: str, b: str) -> bool:
    """Equal, one a prefix of the other (Kamrup / Kamrup Metropolitan), or nearly equal."""
    x, y = norm(a), norm(b)
    return (
        x == y
        or x.startswith(y)
        or y.startswith(x)
        or difflib.SequenceMatcher(None, x, y).ratio() >= 0.8
    )


def locate(text: str, gaz: Gazetteer | None = None) -> Located:
    gaz = gaz or load_gazetteer()
    out = Located()
    text = text.replace("\r", "\n")

    pin_matches = list(_PIN.finditer(text))
    pin_span: tuple[int, int] | None = None
    if pin_matches:
        last = pin_matches[-1]
        code = last.group(1) + last.group(2)
        pin_span = (last.start(), last.end())
        out.pin_info = gaz.pin(code)
        out.pincode = FieldValue(code, 0.95 if out.pin_info else 0.5)
        if not out.pin_info:
            out.warnings.append(f"PIN code {code} is not in the India Post directory")

    toks = [t for t in _tokens(text) if not (pin_span and pin_span[0] <= t.start < pin_span[1])]
    taken: set[int] = set()
    # a label such as "PIN" or "Pincode:" directly before the number goes with it
    if pin_span:
        for i, t in enumerate(toks):
            if t.end <= pin_span[0] and t.key in _PIN_LABELS and pin_span[0] - t.end <= 3:
                taken.add(i)
    pinfo = out.pin_info

    # state: a two-letter code only counts right before the PIN code or at the very end
    state_key: str | None = None
    state_conf = 0.95
    for i, j, key, conf in _find(toks, gaz.states, gaz.state_keys, taken, 0.86):
        state_key, state_conf = key, conf
        taken.update(range(i, j + 1))
        break
    if state_key is None:
        for i in (len(toks) - 1, len(toks) - 2):
            if 0 <= i < len(toks) and i not in taken and len(toks[i].key) == 2:
                state = load_codes(gaz).get(toks[i].key.upper())
                if state and (pin_span is None or toks[i].end <= pin_span[0] + 1):
                    state_key, state_conf = norm(state), 0.8
                    taken.add(i)
                    break
    if state_key:
        out.state = FieldValue(gaz.states.get(state_key, state_key), state_conf, "lookup")

    states_ok = {out.state.value} if out.state else (
        {pinfo.state} if pinfo else None
    )  # fmt: skip

    def district_ok(key: str) -> bool:
        return states_ok is None or bool(gaz.districts[key][1] & states_ok)

    district_spans: list[Match] = [
        m for m in _find(toks, gaz.districts, gaz.district_keys, taken, 0.88) if district_ok(m[2])
    ]
    chosen_district = _last(district_spans)
    if chosen_district:
        i, j, key, conf = chosen_district
        taken.update(range(i, j + 1))
        out.district = FieldValue(gaz.districts[key][0], conf, "lookup")

    def city_ok(key: str) -> bool:
        # a name from the official list counts only in a state that has a city of that name
        allowed = gaz.city_states.get(key)
        return allowed is None or states_ok is None or bool(allowed & states_ok)

    city_spans = [
        m for m in _find(toks, gaz.cities, gaz.city_keys, taken, 0.88) if city_ok(m[2])
    ]
    chosen_city = _last(city_spans)
    if chosen_city:
        i, j, key, conf = chosen_city
        taken.update(range(i, j + 1))
        out.city = FieldValue(gaz.cities[key], conf, "lookup")
    elif chosen_district and chosen_district[2] in gaz.cities:
        out.city = FieldValue(
            gaz.cities[chosen_district[2]], 0.6, "lookup"
        )  # the same words, used twice

    # fill what the text did not say from the PIN code, and say when the two disagree
    if pinfo:
        if out.state is None:
            out.state = FieldValue(pinfo.state, 0.9, "pincode")
        elif out.state.value != pinfo.state:
            out.warnings.append(
                f"PIN code {pinfo.pincode} belongs to {pinfo.state}, not {out.state.value}"
            )
        if out.district is None:
            out.district = FieldValue(pinfo.district, 0.9, "pincode")
        elif not _same_place(out.district.value, pinfo.district):
            out.warnings.append(
                f"PIN code {pinfo.pincode} is in {pinfo.district} district, "
                f"the address says {out.district.value}"
            )
        if out.city is None and pinfo.head_offices:
            out.city = FieldValue(pinfo.head_offices[0], 0.7, "pincode")
    elif out.state and out.district and not district_ok(norm(out.district.value)):
        out.warnings.append(f"{out.district.value} is not a district of {out.state.value}")

    out.remainder = _remainder(text, toks, taken, pin_span)
    return out


def load_codes(gaz: Gazetteer) -> dict[str, str]:
    from lockin_api.core.address.reference import load_reference

    return load_reference().state_codes


def _remainder(
    text: str, toks: list[_Tok], taken: set[int], pin_span: tuple[int, int] | None
) -> str:
    """The text without the matched words and the PIN code, with a comma where each was."""
    cut = [(toks[i].start, toks[i].end) for i in taken]
    if pin_span:
        cut.append(pin_span)
    pieces, pos = [], 0
    for start, end in sorted(cut):
        pieces.append(text[pos:start])
        pieces.append(" , ")
        pos = end
    pieces.append(text[pos:])
    joined = "".join(pieces)
    return re.sub(r"(\s*,\s*)+", ", ", re.sub(r"\s+", " ", joined)).strip(" ,.-:;")
