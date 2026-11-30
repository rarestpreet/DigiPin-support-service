# Reference data

| File | Content | Source | Licence |
| :--- | :--- | :--- | :--- |
| `districts.json` | 762 districts with their state, state codes used to build `states.json` | [iaseth/data-for-india](https://github.com/iaseth/data-for-india), file `data/readable/districts.json`, downloaded 2026-11-30 | MIT (checked in the repository's LICENSE file, copyright Ankur Seth) |
| `states.json` | 36 states and union territories with codes | Derived from the same file | MIT |
| State `aliases` | Common alternative spellings (Orissa, Pondicherry, Delhi, J&K and similar) | Written by hand by the project team | Project |

Notes
- This is a third-party GitHub dataset, not the government's Local Government Directory (LGD) itself. Names can lag recent district changes. Check against the LGD before making claims about completeness.
- Only the fields `name` and `state` from the district file are kept. Population, area and headquarters are dropped.
- Keep the licence notice above when redistributing.
- Two state names were shortened to the common form: "National Capital Territory of Delhi" is stored as "Delhi", "Andaman and Nicobar" as "Andaman and Nicobar Islands". The original names are kept as aliases.
- One district name was cleaned: "Shahdara district" is stored as "Shahdara".
