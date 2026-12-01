"""The address pipeline: split into two parts, format the second, parse, and merge.

1. Part 1 (PIN code, state, district, city) is found by lookup and fuzzy search (locator).
2. Part 2 (everything else) is rewritten with commas (formatter, rules now, a model later).
3. The formatted part 2 goes through the field parser (street, locality, landmark, unit, floor).
4. The two parts are merged. Lookup values win for the four part-1 fields.
"""

from __future__ import annotations

from digipin_api.core.address.formatter import Formatter, RuleFormatter
from digipin_api.core.address.gazetteer import Gazetteer, load_gazetteer
from digipin_api.core.address.locator import locate
from digipin_api.core.address.models import FieldValue, ParsedAddress
from digipin_api.core.address.parser import parse_address

PART1 = ("city", "district", "state", "pincode")


def parse_with_lookup(
    text: str, gaz: Gazetteer | None = None, formatter: Formatter | None = None
) -> ParsedAddress:
    gaz = gaz or load_gazetteer()
    formatter = formatter or RuleFormatter()

    located = locate(text, gaz)
    formatted = formatter.format(located.remainder)

    # Give the field parser the formatted part 2 plus the city and state, so that its usual
    # position rules still see a normal address. Part-1 values are put back below.
    tail = ", ".join(
        p for p in (located.city and located.city.value, located.state and located.state.value) if p
    )
    pin = located.pincode.value if located.pincode else ""
    parsed = parse_address(", ".join(p for p in (formatted, tail, pin) if p))

    for name in PART1:
        value: FieldValue | None = getattr(located, name)
        if value:
            parsed.fields[name] = value
    if located.city is None and (guess := parsed.fields.get("city")):
        # nothing official matched, so this is the parser's position guess: say so
        parsed.fields["city"] = FieldValue(guess.value, min(guess.confidence, 0.5), guess.source)
    parsed.warnings = [
        *located.warnings,
        *(w for w in parsed.warnings if w not in located.warnings),
    ]
    parsed.formatted = formatted
    parsed.pin_info = located.pin_info
    return parsed
