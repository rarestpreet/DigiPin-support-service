"""Print per-field parser accuracy on generated addresses. Not a test.

Usage: uv run python -m tests.accuracy_report [cases_per_group] [base_seed]
"""

from __future__ import annotations

import sys

from digipin_api.core.address import parse_address
from tests.fixtures.address_generator import FIELDS, build_case, same

GROUPS = ("clean", "messy", "unseen_keyword", "unseen_plain")


def main() -> None:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    base = int(sys.argv[2]) if len(sys.argv) > 2 else 100000
    print(f"{count} generated addresses per group, seeds from {base}\n")
    print(f"{'group':<16}" + "".join(f"{f:>10}" for f in FIELDS) + f"{'false+':>9}")
    for group in GROUPS:
        correct = dict.fromkeys(FIELDS, 0)
        total = dict.fromkeys(FIELDS, 0)
        false_positive = 0
        for i in range(count):
            case = build_case(base + i, group)
            parsed = parse_address(case.text)
            for name in FIELDS:
                got = parsed.value(name)
                if name in case.expected:
                    total[name] += 1
                    correct[name] += same(case.expected[name], got)
                elif got is not None:
                    false_positive += 1
        row = "".join(
            f"{correct[f] / total[f]:>10.3f}" if total[f] else f"{'-':>10}" for f in FIELDS
        )
        print(f"{group:<16}{row}{false_positive:>9}")


if __name__ == "__main__":
    main()
