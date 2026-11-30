"""Rule-based parser for Indian free-text addresses.

Pipeline: pull out the PIN code, split into segments, expand abbreviations, peel off landmark,
floor and unit from each segment, find the state, then classify what is left by gazetteer and
keyword. Anything still unclassified is placed by position (see _assign_residuals).

Known weakness, by design of a rule-based approach: a district or city that is in no list and has
no keyword (District, Dist) cannot be told apart from a locality, so it is placed by position at
low confidence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from digipin_api.core.address.models import FIELD_NAMES, FieldValue, ParsedAddress
from digipin_api.core.address.reference import Reference, load_reference, norm

ABBREVIATIONS = {
    "rd": "road",
    "nr": "near",
    "opp": "opposite",
    "apt": "apartment",
    "apts": "apartments",
    "soc": "society",
    "sec": "sector",
    "blk": "block",
    "ph": "phase",
    "ext": "extension",
    "mkt": "market",
    "bldg": "building",
    "flr": "floor",
    "dist": "district",
    "dt": "district",
    "ngr": "nagar",
    "col": "colony",
    "hno": "house number",
    "ave": "avenue",
    "hwy": "highway",
}
_ABBR = re.compile(r"\b(" + "|".join(ABBREVIATIONS) + r")\b\.?", re.IGNORECASE)
_TRAILING_ST = re.compile(r"\bst\b\.?\s*$", re.IGNORECASE)
_HOUSE_NO = re.compile(r"\bh\.?\s*no\b\.?", re.IGNORECASE)

_SPLIT = re.compile(r"[,;|\n]+|\s+-\s+")
_SPACE = re.compile(r"\s+")

_PIN = re.compile(
    r"(?:\b(?:pin\s*code|pincode|pin|postal\s*code)\s*[:\-]?\s*)?(?<!\d)([1-8]\d{2})\s?(\d{3})(?!\d)",
    re.IGNORECASE,
)

_LANDMARK = re.compile(
    r"\b(?:near|opposite|behind|beside|besides|next to|adjacent to|in front of|above|landmark)\b"
    r"\s*[:\-]?\s*",
    re.IGNORECASE,
)

_FLOOR_WORDS = {
    "ground": "0",
    "first": "1",
    "second": "2",
    "third": "3",
    "fourth": "4",
    "fifth": "5",
    "sixth": "6",
    "seventh": "7",
    "eighth": "8",
    "ninth": "9",
    "tenth": "10",
    "top": "top",
    "basement": "basement",
}
_FLOOR_ORD = re.compile(r"\b(\d{1,2})\s*(?:st|nd|rd|th)?\s*floor\b", re.IGNORECASE)
_FLOOR_NUM = re.compile(r"\bfloor\s*(?:number|no|#|:)?\s*\.?\s*(\d{1,2})\b", re.IGNORECASE)
_FLOOR_WORD = re.compile(r"\b(" + "|".join(_FLOOR_WORDS) + r")\s+floor\b", re.IGNORECASE)

_UNIT_KEYWORD = re.compile(
    r"\b(?:flat|apartment|unit|house|plot|shop|room|office|door|villa|bungalow|quarter|qtr)\b"
    r"\s*(?:number|no|#)?\s*[.:#\-]?\s*([A-Za-z]?[-/]?\d[\w/\-]*(?:\s[A-Za-z](?![A-Za-z]))?)",
    re.IGNORECASE,
)
_UNIT_LEADING_NO = re.compile(r"^\s*no\.?\s*(\d[\w/\-]*)", re.IGNORECASE)
_UNIT_BARE = re.compile(r"^[A-Za-z]?[-/ ]?\d{1,5}[A-Za-z]?(?:[-/](?:\d{1,5}|[A-Za-z])[A-Za-z]?)*$")

_STREET_WORDS = (
    "road|street|lane|marg|path|avenue|highway|bypass|expressway|gali|drive|boulevard|cross|"
    "flyover|sadak|rasta"
)
_LOCALITY_WORDS = (
    "sector|phase|block|colony|nagar|vihar|enclave|extension|society|apartment|apartments|tower|"
    "towers|residency|heights|complex|township|puram|pura|ganj|bagh|park|market|bazaar|mohalla|"
    "ward|village|gaon|basti|town|layout|area|estate|garden|gardens|hills|valley|stage|sadan|"
    "bhawan|building|chowk|circle|plaza|mall|campus|industrial|nagri|wadi|pada|peth"
)
_STREET = re.compile(rf"\b(?:{_STREET_WORDS})\b", re.IGNORECASE)
_LOCALITY = re.compile(rf"\b(?:{_LOCALITY_WORDS})\b", re.IGNORECASE)
_DISTRICT_KEYWORD = re.compile(r"^(?:district\s*[:\-]?\s*(.+)|(.+?)\s+district)$", re.IGNORECASE)


@dataclass
class _Chunk:
    kind: str | None  # None until classified
    text: str
    confidence: float = 0.0


def expand_abbreviations(text: str) -> str:
    def replace(match: re.Match[str]) -> str:
        word = ABBREVIATIONS[match.group(1).lower()]
        return word.capitalize() if match.group(1)[0].isupper() else word

    text = _HOUSE_NO.sub("house number", text)
    text = _ABBR.sub(replace, text)
    return _TRAILING_ST.sub("Street", text)


def _tidy(text: str) -> str:
    text = _SPACE.sub(" ", text).strip(" .:;,-#")
    return text.title() if text.islower() or text.isupper() else text


def _extract_pincode(text: str) -> tuple[str | None, str]:
    matches = list(_PIN.finditer(text))
    if not matches:
        return None, text
    last = matches[-1]
    return last.group(1) + last.group(2), text[: last.start()] + " , " + text[last.end() :]


def _extract_floor(text: str) -> tuple[str, str | None]:
    for pattern in (_FLOOR_ORD, _FLOOR_NUM, _FLOOR_WORD):
        match = pattern.search(text)
        if match:
            raw = match.group(1).casefold()
            value = _FLOOR_WORDS.get(raw, str(int(raw)) if raw.isdigit() else raw)
            return text[: match.start()] + " " + text[match.end() :], value
    return text, None


def _extract_unit(text: str) -> tuple[str, str | None]:
    for pattern in (_UNIT_KEYWORD, _UNIT_LEADING_NO):
        match = pattern.search(text)
        if match:
            return text[: match.start()] + " " + text[match.end() :], match.group(1).upper()
    return text, None


def _match_state(text: str, ref: Reference) -> tuple[str, str, float] | None:
    """Return (state, remaining head text, confidence) if the text is or ends with a state."""
    key = norm(text)
    if key in ref.states:
        return ref.states[key], "", 0.95
    if text.strip().upper() in ref.state_codes and len(text.strip()) == 2:
        return ref.state_codes[text.strip().upper()], "", 0.8  # a whole segment, any case
    if key in ref.districts:
        return None  # "North Goa", "New Delhi" and similar are districts, not state suffixes
    tokens = text.split()
    for count in range(min(5, len(tokens) - 1), 0, -1):
        tail = " ".join(tokens[-count:])
        head = " ".join(tokens[:-count])
        if norm(tail) in ref.states:
            return ref.states[norm(tail)], head, 0.85
        if count == 1 and tail.isupper() and tail in ref.state_codes:
            return ref.state_codes[tail], head, 0.75
    return None


def _classify_by_keyword(text: str) -> tuple[str, float] | None:
    street = [m.end() for m in _STREET.finditer(text)]
    locality = [m.end() for m in _LOCALITY.finditer(text)]
    if street and (not locality or street[-1] >= locality[-1]):
        return "street", 0.8
    if locality:
        return "locality", 0.75
    return None


def parse_address(text: str, reference: Reference | None = None) -> ParsedAddress:
    ref = reference or load_reference()
    pincode, text = _extract_pincode(text.replace("\r", "\n"))

    chunks: list[_Chunk] = []
    for segment in _SPLIT.split(text):
        segment = expand_abbreviations(_SPACE.sub(" ", segment).strip(" .:;-"))
        if not segment:
            continue
        head = segment
        match = _LANDMARK.search(head)
        if match:
            landmark = head[match.end() :].strip(" .:;-")
            head = head[: match.start()]
            if landmark:
                chunks.append(_Chunk("landmark", landmark, 0.85))
        head, floor = _extract_floor(head)
        if floor:
            chunks.append(_Chunk("floor", floor, 0.9))
        head, unit = _extract_unit(head)
        if unit:
            chunks.append(_Chunk("unit", unit, 0.9))
        head = head.strip(" .:;-#")
        if head:
            chunks.append(_Chunk(None, head))

    state = _find_state(chunks, ref)
    for chunk in chunks:
        if chunk.kind is None:
            _classify(chunk, ref, state)

    return _assemble(chunks, pincode, state)


def _find_state(chunks: list[_Chunk], ref: Reference) -> str | None:
    for index in range(len(chunks) - 1, -1, -1):
        chunk = chunks[index]
        if chunk.kind is not None:
            continue
        found = _match_state(chunk.text, ref)
        if found:
            state, head, confidence = found
            if head.strip():
                chunk.text = head
                chunks.insert(index + 1, _Chunk("state", state, confidence))
            else:
                chunk.kind, chunk.text, chunk.confidence = "state", state, confidence
            return state
    return None


def _classify(chunk: _Chunk, ref: Reference, state: str | None) -> None:
    text = chunk.text
    if _UNIT_BARE.match(text) and len(text) <= 10:
        chunk.kind, chunk.text, chunk.confidence = "unit", text.upper(), 0.6
        return
    keyword = _DISTRICT_KEYWORD.match(text)
    if keyword:
        chunk.kind, chunk.text, chunk.confidence = (
            "district",
            keyword.group(1) or keyword.group(2),
            0.9,
        )
        return
    known = ref.districts.get(norm(text))
    if known and (state is None or state in known[1]):
        chunk.kind, chunk.text, chunk.confidence = "district_known", known[0], 0.8
        return
    guessed = _classify_by_keyword(text)
    if guessed:
        chunk.kind, chunk.confidence = guessed
        return
    chunk.kind = "residual"


def _assemble(chunks: list[_Chunk], pincode: str | None, state: str | None) -> ParsedAddress:
    collected: dict[str, list[str]] = {name: [] for name in FIELD_NAMES}
    confidence: dict[str, float] = {}

    def add(name: str, value: str, conf: float) -> None:
        collected[name].append(value)
        confidence[name] = max(confidence.get(name, 0.0), conf)

    for chunk in chunks:
        if chunk.kind in ("unit", "floor", "landmark", "street", "locality", "state"):
            if chunk.kind in ("unit", "floor", "state") and collected[chunk.kind]:
                continue  # keep the first unit and floor, and the state already chosen
            add(chunk.kind, chunk.text, chunk.confidence)
        elif chunk.kind == "district":
            add("district", chunk.text, chunk.confidence)

    _assign_residuals(chunks, collected, add)

    result = ParsedAddress()
    for name, parts in collected.items():
        if not parts:
            continue
        if name in ("street", "locality", "landmark", "city", "district"):
            value = ", ".join(_tidy(part) for part in parts)
        else:
            value = parts[0]
        result.fields[name] = FieldValue(value, round(confidence[name], 2))

    if pincode:
        result.fields["pincode"] = FieldValue(pincode, 0.95)
    for name in ("pincode", "state"):
        if result.fields[name] is None:
            result.warnings.append(f"missing_{name}")
    if result.fields["city"] is None and result.fields["district"] is None:
        result.warnings.append("missing_city_or_district")
    if state and result.fields["state"] is None:  # pragma: no cover - safety net
        result.fields["state"] = FieldValue(state, 0.5)
    return result


def _assign_residuals(chunks, collected, add) -> None:
    anchors = [i for i, c in enumerate(chunks) if c.kind in ("street", "locality", "unit")]
    last_anchor = anchors[-1] if anchors else -1
    tail = [
        c
        for i, c in enumerate(chunks)
        if c.kind in ("residual", "district_known") and i > last_anchor
    ]
    before = [c for i, c in enumerate(chunks) if c.kind == "residual" and i <= last_anchor]

    known = [c for c in tail if c.kind == "district_known"]
    plain = [c for c in tail if c.kind == "residual"]

    # Leading unnamed pieces: a building or street name before the first anchor word.
    for chunk in before:
        if not collected["street"]:
            add("street", chunk.text, 0.4)
        else:
            add("locality", chunk.text, 0.4)

    if plain:
        add("city", plain[-1].text, 0.6 if len(plain) == 1 else 0.55)
        if len(plain) > 1:
            add("locality", ", ".join(c.text for c in plain[:-1]), 0.5)
        for chunk in known:
            add("district", chunk.text, chunk.confidence)
    elif len(known) == 1:
        # A single listed district name with no other place name is most often the city.
        add("city", known[0].text, 0.5)
    elif len(known) >= 2:
        add("city", known[0].text, 0.5)
        add("district", known[-1].text, known[-1].confidence)
