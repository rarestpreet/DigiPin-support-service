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


@dataclass
class ParsedAddress:
    """Nine address fields (None when not found) plus warnings about the input."""

    fields: dict[str, FieldValue | None] = field(default_factory=lambda: dict.fromkeys(FIELD_NAMES))
    warnings: list[str] = field(default_factory=list)

    def value(self, name: str) -> str | None:
        found = self.fields.get(name)
        return found.value if found else None

    def geocode_parts(self) -> list[str]:
        """Fields useful to a geocoder, most specific first. Unit, floor and landmark excluded."""
        names = ("street", "locality", "city", "district", "state", "pincode")
        return [v for n in names if (v := self.value(n))]
