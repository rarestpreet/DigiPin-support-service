"""Reference lists: Indian states, union territories and districts (see core/data/README.md)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)
_SPACE = re.compile(r"\s+")


def norm(text: str) -> str:
    """Case-folded text with punctuation removed, for matching only."""
    text = text.casefold().replace("&", " and ")
    return _SPACE.sub(" ", _PUNCT.sub(" ", text)).strip()


@dataclass(frozen=True)
class Reference:
    states: dict[str, str]  # normalised name or alias -> canonical state name
    state_codes: dict[str, str]  # upper-case code -> canonical state name
    districts: dict[str, tuple[str, set[str]]]  # normalised name -> (canonical name, states)
    state_names_longest_first: tuple[str, ...]


@lru_cache(maxsize=1)
def load_reference() -> Reference:
    base = resources.files("digipin_api.core") / "data"
    states_raw = json.loads((base / "states.json").read_text(encoding="utf-8"))
    districts_raw = json.loads((base / "districts.json").read_text(encoding="utf-8"))

    states: dict[str, str] = {}
    codes: dict[str, str] = {}
    for state in states_raw:
        canonical = state["name"]
        codes[state["code"]] = canonical
        for name in [canonical, *state["aliases"]]:
            states[norm(name)] = canonical

    districts: dict[str, tuple[str, set[str]]] = {}
    for district in districts_raw:
        key = norm(district["name"])
        canonical, owners = districts.get(key, (district["name"], set()))
        owners.add(district["state"])
        districts[key] = (canonical, owners)

    return Reference(
        states=states,
        state_codes=codes,
        districts=districts,
        state_names_longest_first=tuple(sorted(states, key=len, reverse=True)),
    )
