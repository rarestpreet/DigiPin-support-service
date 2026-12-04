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


## pincodes.json.gz

Built by `scripts/build_pincode_data.py` from the **All India Pincode Directory** published by the Department of Posts, Government of India, on data.gov.in (https://data.gov.in/resource/all-india-pincode-directory-till-last-month), under the Government Open Data Licence - India (GODL-India). The CSV used was read from a GitHub mirror of that file (`dropdevrahul/pincodes-india`, last updated 2024-06-30), so it may lag the current directory.

Kept per PIN code: state, district, post office names, head office names, a centre point and radius. Cleaning: the `TEST OFFICE` row (PIN 999999) is dropped, coordinates outside India are dropped, a PIN centre more than 150 km from its district median is replaced by the district centre and marked coarse, and district spellings are mapped to the names in `districts.json` where they are close. The directory has no city column.


## Street names (F29, experiment, not used by the parser)

`scripts/build_street_data.py` pulls named roads for a bounding box from OpenStreetMap through the Overpass API and keeps only names the parser's keyword rules do not already catch. Output goes to `data/streets/<city>.json`. Data is © OpenStreetMap contributors, ODbL 1.0: keep the attribution, and a published database built from it must stay under ODbL.

Measured on Noida (bbox 28.56,77.34,28.64,77.42, 2026-12-04): 173 distinct names, 164 (95%) already caught by the keyword rules, 9 extra (bare names such as "Ashiana Upwan", plus noise like "gate"). That is too little gain to wire into the parser, so it is not. One city only; other cities were not fetched.
