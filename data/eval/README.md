# Labelled real-address set (F17)

Target: **300 to 500 real, non-sensitive addresses**, each labelled by hand into the nine parser fields and given a reference coordinate that a second person confirmed. This set is the only honest basis for an accuracy claim. The generated addresses in `tests/` are not.

**Status: tooling only. `addresses.csv` has no verified rows yet.** The team has to collect and label them. Nobody, including an AI assistant, can supply real verified coordinates for you.

## What counts as a usable address

- Public places: shops, institutions, offices, hospitals, schools, bus stands, markets, temples, landmarks.
- Houses only if the house number is removed or changed and the owner is not identifiable.
- No names of people, phone numbers or emails in the address text. The validator rejects phone numbers and emails.
- Spread them: at least 4 cities, a mix of metro and small-town, and a mix of tidy and messy writing. Include addresses with only a landmark, with no PIN, in Hinglish, and with abbreviations. A set of only clean addresses proves nothing.

## How to label (one person)

1. Copy the address exactly as a customer would type it into `address`. Do not tidy it.
2. **Label from the text alone. Do not run the parser first.** Labels copied from the parser's output would make the parser look better than it is.
3. Fill each field with what the text says. Leave a field empty if the text does not contain it. Do not guess a missing city or PIN.
   - `unit`: the flat or house number only (`302`, `B-12`), without the word Flat.
   - `floor`: `0` ground, `1`, `2`, ... , `top`, `basement`.
   - `landmark`: the place name without the word Near or Opposite.
   - `state`: the full official name, for example `Uttar Pradesh`, `Delhi`.
4. `latitude` and `longitude`: open the place in a map, put the pin on the building entrance, copy the coordinates (6 decimals). Write where you got them in `coord_source` (for example `OpenStreetMap, pin on entrance`).
5. Set `labelled_by` to your name and `status` to `draft`.

## How to verify (a different person)

Check every field against the text, and check the pin on the map. Fix mistakes, then set `verified_by` to your name (must differ from `labelled_by`) and `status` to `verified`. For at least 50 rows, label them independently twice and record the agreement in the paper.

## Columns

`id, address, unit, floor, street, locality, landmark, city, district, state, pincode, latitude, longitude, coord_source, labelled_by, verified_by, status, notes`

## Check the file

```bash
uv run python scripts/validate_eval_set.py            # checks data/eval/addresses.csv
uv run python scripts/validate_eval_set.py --strict   # also fails if fewer than 300 verified rows
```

## The one row already in the file

Row `1` is a **draft** based on the official DIGIPIN specification, whose example gives the coordinates of Dak Bhawan (28.622788, 77.213033, code `39J49LL8T4`). The field labels in that row were written by the project team and still need a second person's check.
