from __future__ import annotations

from dataclasses import dataclass, field

FIELD_NAMES = (
    "unit",
    "floor",
    "street",
    "locality",
    "landmark",
    "city",
    "district",
    "state",
    "pincode",
)


@dataclass(frozen=True)
class FieldValue:
    value: str
    confidence: float
    # text: read from the address. lookup: matched to an official name.
    # pincode: filled in from the PIN code.
    source: str = "text"


@dataclass
class ParsedAddress:
    """Nine address fields (None when not found) plus warnings about the input."""

    fields: dict[str, FieldValue | None] = field(default_factory=lambda: dict.fromkeys(FIELD_NAMES))
    warnings: list[str] = field(default_factory=list)
    formatted: str | None = None  # the second part of the address after the formatter step
    pin_info: object | None = None  # PinInfo when the PIN code is in the India Post directory

    def value(self, name: str) -> str | None:
        found = self.fields.get(name)
        return found.value if found else None

    def geocode_parts(self) -> list[str]:
        """Fields useful to a geocoder, most specific first. Unit, floor and landmark excluded."""
        names = ("street", "locality", "city", "district", "state", "pincode")
        return [v for n in names if (v := self.value(n))]


def normalized_address(parsed: ParsedAddress) -> str:
    """The fields written in one standard order, small to large, with commas."""
    v = parsed.value
    unit = v("unit")
    floor = f"Floor {v('floor')}" if v("floor") else None
    tail = " ".join(p for p in (v("state"), v("pincode")) if p)
    district = (
        v("district") if (v("district") or "").casefold() != (v("city") or "").casefold() else None
    )
    parts = [unit, floor, v("street"), v("locality"), v("landmark"), v("city"), district, tail]
    return ", ".join(p for p in parts if p)
