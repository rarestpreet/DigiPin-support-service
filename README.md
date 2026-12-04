![sher-lockin](frontend/assets/banner.jpg)

# sher-lockin

*We'll find you, even if your address can't.* A low-budget address detective, still in training.

Turns messy Indian addresses into precise [DIGIPIN](docs/digipin/DIGIPIN_Technical_document.pdf) location codes, and DIGIPIN codes back into coordinates and map-ready links. FastAPI service, plain HTML demo site, Python and JavaScript/TypeScript SDKs.

B.Tech major project, KIET Group of Institutions. Status and evidence: [docs/tasks.md](docs/tasks.md). Everything in scope: [docs/scope.md](docs/scope.md).

## Run it

```bash
uv sync
cp .env.example .env
uv run uvicorn lockin_api.main:create_app --factory --reload
```

Open http://localhost:8000 for the demo page and http://localhost:8000/docs for the API.
With `API_KEYS` empty in `.env`, no key is needed. To require keys: `uv run python scripts/make_api_key.py myclient 60`, then put the printed entry in `API_KEYS`.

## Use it

```python
from lockin_sdk import LockinClient  # sdks/python

client = LockinClient("http://localhost:8000")
client.digipin_to_coordinates("39J49LL8T4").map.google_maps_url
client.address_to_digipin("Sector 62, Noida, Uttar Pradesh").match_level  # check how much matched
```

```ts
import { LockinClient } from "lockin-sdk";       // sdks/typescript
const client = new LockinClient("http://localhost:8000");
(await client.digipinToCoordinates("39J49LL8T4")).map.googleMapsUrl;
```

## Run with Docker

```bash
docker build -t lockin-api .
docker run --rm -p 8000:10000 -e PORT=10000 lockin-api    # http://localhost:8000
```

## Deploy on Render (free plan)

Push the repo, then in Render choose New, Blueprint, and select it. `render.yaml` creates one Docker web service that serves the API and the demo page. In the dashboard set `API_KEYS` (make entries with `scripts/make_api_key.py`) and, only if another site calls the API, `CORS_ORIGINS`. The free plan sleeps when idle, so the first request after a pause is slow, and it loses the cache on restart.

## Test it

```bash
uv run pytest      # DIGIPIN encode/decode, address parsing, address <-> DIGIPIN with a mock geocoder
```

## Limits worth knowing

- Address lookups use the public Nominatim server (about 1 request per second). OpenStreetMap coverage in India is often only city or locality level, so check `match_level`.
- The parser is rule-based. Its accuracy is measured on generated addresses only, until the real labelled set in `data/eval/` is collected.
- Live demo: https://digipin-address-service.onrender.com (free plan, sleeps when idle). That is the service's first name; `render.yaml` now names the service `sher-lockin`, so the address becomes `https://sher-lockin.onrender.com` once the Blueprint is applied again. No SDK published to PyPI or npm.

## Credits

The DIGIPIN grid code is an open standard by India Post, Department of Posts, Ministry of Communications, Government of India. The encoder and decoder here are written from the official specification ([docs/digipin/](docs/digipin/)). The official reference implementation is at [github.com/INDIAPOST-gov/digipin](https://github.com/INDIAPOST-gov/digipin). sher-lockin is an independent project and is not affiliated with or endorsed by India Post. Other data sources and their licences are listed in [src/lockin_api/core/data/README.md](src/lockin_api/core/data/README.md).

AI assistants: read [.agents/AGENTS.md](.agents/AGENTS.md) first.
