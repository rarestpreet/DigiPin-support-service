# DIGIPIN Address Service

Turns messy Indian addresses into precise [DIGIPIN](docs/digipin/DIGIPIN_Technical_document.pdf) location codes, and DIGIPIN codes back into coordinates and map-ready links. FastAPI service, plain HTML demo site, Python and JavaScript/TypeScript SDKs.

B.Tech major project, KIET Group of Institutions. Status and evidence: [docs/tasks.md](docs/tasks.md). Everything in scope: [docs/scope.md](docs/scope.md).

## Run it

```bash
uv sync
cp .env.example .env
uv run uvicorn digipin_api.main:create_app --factory --reload
```

Open http://localhost:8000 for the demo page and http://localhost:8000/docs for the API.
With `API_KEYS` empty in `.env`, no key is needed. To require keys: `uv run python scripts/make_api_key.py myclient 60`, then put the printed entry in `API_KEYS`.

## Use it

```python
from digipin_sdk import DigipinClient  # sdks/python

client = DigipinClient("http://localhost:8000")
client.digipin_to_coordinates("39J49LL8T4").map.google_maps_url
client.address_to_digipin("Sector 62, Noida, Uttar Pradesh").match_level  # check how much matched
```

```ts
import { DigipinClient } from "digipin-sdk";       // sdks/typescript
const client = new DigipinClient("http://localhost:8000");
(await client.digipinToCoordinates("39J49LL8T4")).map.googleMapsUrl;
```

## Test it

```bash
uv run pytest      # DIGIPIN encode/decode, address parsing, address <-> DIGIPIN with a mock geocoder
```

## Limits worth knowing

- Address lookups use the public Nominatim server (about 1 request per second). OpenStreetMap coverage in India is often only city or locality level, so check `match_level`.
- The parser is rule-based. Its accuracy is measured on generated addresses only, until the real labelled set in `data/eval/` is collected.
- Not deployed yet, no SDK published to PyPI or npm.

AI assistants: read [.agents/AGENTS.md](.agents/AGENTS.md) first.
