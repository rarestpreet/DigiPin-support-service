"""Official place data: PIN code to state, district and a centre point (India Post directory).

Built by scripts/build_pincode_data.py from the All India Pincode Directory (Department of Posts,
data.gov.in, Government Open Data Licence - India). The directory has no city column, so cities
are the head-office names plus district names plus a few well-known alternative names.
"""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

from lockin_api.core.address.reference import Reference, load_reference, norm

# Old or common names people still write, mapped to the current name.
CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "calcutta": "Kolkata",
    "madras": "Chennai",
    "gurgaon": "Gurugram",
    "poona": "Pune",
    "baroda": "Vadodara",
    "mysore": "Mysuru",
    "cochin": "Kochi",
    "trivandrum": "Thiruvananthapuram",
    "allahabad": "Prayagraj",
    "benares": "Varanasi",
    "banaras": "Varanasi",
    "vizag": "Visakhapatnam",
    "bengaluru": "Bengaluru",
    "kochi": "Kochi",
    "noida": "Noida",
    "greater noida": "Greater Noida",
    "navi mumbai": "Navi Mumbai",
    "new delhi": "New Delhi",
    "delhi": "Delhi",
}
# Single words that are district names in some states but are usually plain directions in text.
NOT_PLACES = {"east", "west", "north", "south", "central", "city", "rural", "urban", "new", "old"}
STREET_WORDS = {
    "marg",
    "road",
    "rd",
    "street",
    "lane",
    "path",
    "nagar",
    "colony",
    "bazar",
    "bazaar",
}
URBAN_WORDS = ("urban", "rural", "city", "metropolitan", "metro")


@dataclass(frozen=True)
class PinInfo:
    pincode: str
    state: str
    district: str
    offices: tuple[str, ...]  # post office names, hints for localities
    head_offices: tuple[str, ...]  # head office names, hints for the city
    lat: float | None
    lon: float | None
    radius_km: float | None  # how far the offices of this PIN are spread around the centre
    coarse: bool = False  # True when the centre is the district's, not this PIN's own offices


@dataclass(frozen=True)
class Gazetteer:
    pins: dict[str, PinInfo]
    cities: dict[str, str]  # normalised name -> display name
    districts: dict[str, tuple[str, frozenset[str]]]  # normalised name -> (name, states)
    states: dict[str, str]  # normalised name or alias -> state name
    city_states: dict[str, frozenset[str]]  # official city key -> states that have one by that name
    city_keys: tuple[str, ...]
    district_keys: tuple[str, ...]
    state_keys: tuple[str, ...]

    def pin(self, code: str | None) -> PinInfo | None:
        return self.pins.get(code) if code else None


def _build(reference: Reference, payload: dict, official: list[dict] | None = None) -> Gazetteer:
    pins: dict[str, PinInfo] = {}
    districts: dict[str, tuple[str, set[str]]] = {
        k: (name, set(owners)) for k, (name, owners) in reference.districts.items()
    }
    cities: dict[str, str] = {}
    for code, e in payload["pins"].items():
        pins[code] = PinInfo(
            code,
            e["s"],
            e["d"],
            tuple(e["o"]),
            tuple(e["h"]),
            e.get("lat"),
            e.get("lon"),
            e.get("r"),
            e.get("a") == "district",
        )
        key = norm(e["d"])
        name, owners = districts.get(key, (e["d"], set()))
        owners.add(e["s"])
        districts[key] = (name, owners)
    for name in payload["head_offices"]:
        if norm(name).split()[-1] not in STREET_WORDS:  # "Sansad Marg HO" is a street, not a city
            cities[norm(name)] = name
    for name, _owners in districts.values():
        cities.setdefault(norm(name), name)
        words = norm(name).split()
        if len(words) > 1 and words[-1] in URBAN_WORDS:  # "Bengaluru Urban" is also "Bengaluru"
            cities.setdefault(" ".join(words[:-1]), " ".join(name.split()[:-1]))
    official_states: dict[str, set[str]] = {}
    for item in official or []:  # Local Government Directory urban local bodies
        key = norm(item["n"])
        if not key or key in NOT_PLACES or key.split()[-1] in STREET_WORDS:
            continue
        cities.setdefault(key, item["n"])
        official_states.setdefault(key, set()).add(item["s"])
    for alias, name in CITY_ALIASES.items():
        cities[alias] = name
        official_states.pop(alias, None)
    for key in list(official_states):
        if key in districts or any(norm(h) == key for h in payload["head_offices"]):
            official_states.pop(key)  # already known without a state condition
    for word in NOT_PLACES:
        cities.pop(word, None)
        districts.pop(word, None)
    frozen = {k: (v[0], frozenset(v[1])) for k, v in districts.items()}
    return Gazetteer(
        pins=pins,
        cities=cities,
        city_states={k: frozenset(v) for k, v in official_states.items()},
        districts=frozen,
        states=dict(reference.states),
        city_keys=tuple(cities),
        district_keys=tuple(frozen),
        state_keys=tuple(reference.states),
    )


@lru_cache(maxsize=1)
def load_gazetteer() -> Gazetteer:
    path = resources.files("lockin_api.core") / "data" / "pincodes.json.gz"
    with resources.as_file(path) as real, gzip.open(real, "rt", encoding="utf-8") as f:
        payload = json.load(f)
    cities_path = resources.files("lockin_api.core") / "data" / "cities.json"
    official = json.loads(cities_path.read_text(encoding="utf-8")) if cities_path.is_file() else []
    return _build(load_reference(), payload, official)
