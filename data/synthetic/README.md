# Synthetic locations (F17, generator)

`locations.csv` holds 1,000 invented Indian locations made by `scripts/generate_locations.py`
(seed 42). Create more or different ones with:

```bash
uv run python scripts/generate_locations.py --n 5000 --seed 7 --out /tmp/more.csv
```

## What a complete location looks like

```
Flat 402, 4th Floor, Green Valley Apartments, MG Road, Sector 62, Near Shiv Mandir,
Noida, Gautam Buddha Nagar, Uttar Pradesh - 201301
```

| Part | Column | Always present? |
| :--- | :--- | :--- |
| House or flat number | `house_no` | No, about 2 in 3 |
| Floor | `floor` | No, only for flats |
| Building or society | `building` | No, about 1 in 2 |
| Street | `street` | No, about 3 in 5 |
| Locality (sector, colony, village) | `locality` | No, about 3 in 4 |
| Landmark | `landmark` | No. About 85% when there is no house number, so "opposite the old temple" style addresses appear |
| City, district, state, PIN code | `city`, `district`, `state`, `pincode` | **Yes** |

`style` is how the text was written: `full`, `compact` (state code), `pin_first`, or `messy`
(no commas, abbreviations, all lower or upper case).

## Honest limits

- Names are invented from generic words. City, district and state are real and match each other
  (`places.csv`, 46 cities). PIN codes are random inside a plausible range for the city, so a
  PIN may not belong to the street written next to it.
- These places have no coordinates. This file tests the parser, not geocoding.
- On this set the parser found city, district and street in every `full`, `compact` and
  `pin_first` row, but nothing in `messy` rows without commas. Locality scored about 50%,
  because the parser has no field for a building or society name and merges it into the locality.
  The real-address set (F17, `data/eval/`) is still to be collected.
