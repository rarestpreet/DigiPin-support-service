# Architecture

This document describes what is built and running in sher-lockin. Nothing planned is drawn here (the learned parser is designed but not built; the feedback API, access notes, trust tiers and the confirm component are built and described in section 4.6; see [tasks.md](tasks.md) and decision 18 in [decision_summary.md](decision_summary.md)). Rules behind the layers: [design.md](design.md). Reasons for the choices: [decision_summary.md](decision_summary.md). Evidence per feature: [tasks.md](tasks.md).

Each diagram answers one question. Read them in order: who uses the service (1), how the code is organised (2), what happens to every request (3), what each endpoint does (4), what it talks to (5 to 7), who the clients are (8), and the rules that apply everywhere (9).

## 1. System context: who uses it and what it talks to

```mermaid
flowchart LR
    subgraph Clients
        B["Browser: demo site"]
        PY["Python SDK"]
        TS["TypeScript SDK"]
        H["Any HTTP client:<br/>curl, a business backend"]
        R["Rider with a share link"]
    end
    SVC["sher-lockin service<br/>FastAPI, one Docker container"]
    subgraph Outside["External services"]
        NOM["Nominatim, OpenStreetMap<br/>default geocoder"]
        GOO["Google Geocoding API<br/>opt-in"]
    end
    subgraph Stores["Where data lives"]
        FILES[("Bundled read-only files")]
        MEM[("In-memory: geocoder cache,<br/>rate-limit counters")]
        PG[("Postgres, optional:<br/>saved places, share links")]
    end
    B --> SVC
    PY --> SVC
    TS --> SVC
    H --> SVC
    R --> SVC
    SVC --> NOM
    SVC -.-> GOO
    SVC --- FILES
    SVC --- MEM
    SVC -.-> PG
```

Dashed lines are optional: Google needs `GEOCODER_PROVIDER=google` and a key, Postgres needs `DATABASE_URL`. The service also serves the demo site's static files, so the browser talks to one origin.

| Client type | How it authenticates | What it uses |
| :--- | :--- | :--- |
| Demo site in a browser | Asks for a key only when the server has keys, keeps it in `sessionStorage` for the tab | The three tabs: address, DIGIPIN, My location |
| Python SDK (`lockin_sdk`) | `X-API-Key` header | All address and DIGIPIN calls |
| TypeScript SDK (`lockin-sdk`) | `X-API-Key` header | The same calls |
| Any HTTP client | `X-API-Key` header | Every route, including saved places |
| Rider | No key: the share token in the URL is the credential | Only `GET /shared/{token}` |

## 2. Inside the service: the layers

```mermaid
flowchart TB
    API["api/<br/>middleware, security, routes,<br/>places_routes, errors"]
    SCH["schemas/<br/>request and response models"]
    SRV["services/<br/>digipin_service, address_service,<br/>places_service"]
    CORE["core/<br/>DIGIPIN, address parser,<br/>reference data, map links"]
    PROV["providers/<br/>Geocoder interface:<br/>Nominatim, Google, Mock"]
    STO["storage/<br/>SQLAlchemy tables"]
    API --> SCH
    API --> SRV
    SRV --> CORE
    SRV --> PROV
    SRV --> STO
```

- `core/` has no I/O, no environment variables and no FastAPI, which is why it is fully testable.
- `providers/` hides the map service behind one interface, so the service never names a vendor. Which one runs is chosen by configuration.
- `storage/` is reached only by the saved-places service.
- `main.py` builds the app: it reads settings, builds the geocoder, creates the tables if `DATABASE_URL` is set, registers the middleware, error handlers and routers, and mounts `frontend/`.

## 3. What happens to every request

```mermaid
sequenceDiagram
    participant C as Client
    participant M as middleware
    participant K as API key guard
    participant V as Validation
    participant H as Route handler
    participant S as Service
    C->>M: HTTP request
    M->>M: make trace id, start timer
    M->>K: protected route
    K->>K: hash the key, compare in constant time, count this minute
    K->>V: key accepted
    V->>V: check types, lengths, reject extra fields
    V->>H: valid body
    H->>S: one service call
    S-->>H: result or domain error
    H-->>M: response, or error as one envelope
    M->>M: add X-Trace-Id and rate-limit headers, write one log line
    M-->>C: response
```

- **Public routes** skip the key guard: `/health`, `/shared/{token}` and the static site.
- **Errors** always have the shape `{code, message, details?, traceId}`. Domain errors from the core and services carry a stable code, and the API layer maps each code to an HTTP status (listed in section 4).
- **The log line** has the trace id, method, route template (never the real path, so tokens stay out), status, duration, client address, key name and outcome. It never contains address text or coordinates.
- **Rate limits** are per key, counted in memory over a rolling 60 seconds. The share-link route has its own global limit of 120 lookups a minute.

## 4. Endpoints and how each one works

All routes are under `/api/v1`.

| Method and path | Key | What it does |
| :--- | :--- | :--- |
| GET `/health` | no | Status and whether authentication is on |
| POST `/digipin/encode` | yes | Coordinates to DIGIPIN, cell bounds and map links |
| POST `/digipin/decode` | yes | DIGIPIN to the cell centre, bounds and map links |
| POST `/digipin/prefix` | yes | The square a DIGIPIN prefix names, with its size |
| POST `/digipin/compare` | yes | Shared prefix and distance between two codes |
| POST `/address/parse` | yes | Address text to fields, no network call |
| POST `/address/resolve` | yes | Address text to coordinates and DIGIPIN |
| POST `/address/reverse` | yes | DIGIPIN to the nearest address, a hint |
| POST, GET, DELETE `/places` | yes + `X-Owner-Ref` | Save a place, list or export, erase all |
| GET, PATCH, DELETE `/places/{id}` | yes + `X-Owner-Ref` | Read, change, delete one place |
| POST, GET `/places/{id}/shares` | yes + `X-Owner-Ref` | Create or list share links |
| DELETE `/places/{id}/shares/{shareId}` | yes + `X-Owner-Ref` | Revoke a link |
| GET `/shared/{token}` | no | What a rider sees |

Error codes and statuses: `VALIDATION_ERROR` 422, `COORDINATES_OUT_OF_BOUNDS` 422, `INVALID_DIGIPIN` 422, `ADDRESS_NOT_FOUND` 404, `GEOCODER_UNAVAILABLE` 502, `GEOCODER_RATE_LIMITED` 503, `MISSING_API_KEY` 401, `INVALID_API_KEY` 401, `RATE_LIMITED` 429, `PLACES_DISABLED` 503, `PLACE_NOT_FOUND` 404, `SHARE_NOT_FOUND` 404, `PLACE_LIMIT_REACHED` 409, `NOT_FOUND` 404, `METHOD_NOT_ALLOWED` 405, `INTERNAL_ERROR` 500.

### 4.1 DIGIPIN: encode, decode, prefix, compare

DIGIPIN is India Post's 10-character code for a small square of ground. The code in `core/digipin.py` is written from the official technical document.

- **The grid.** India's bounding box (2.5 to 38.5 N, 63.5 to 99.5 E) is a 36 degree square. At each of 10 levels it is split 4 by 4, and the cell holding the point picks one symbol from a fixed labelled 4 by 4 grid (`F C 9 8 / J 3 2 7 / K 4 5 6 / L M P T`). Ten levels give a cell about 3.8 m wide near the equator, narrower east to west at higher latitudes.
- **Exact arithmetic.** Every grid line is an exact binary fraction of the box, so the code uses exact fractions, not floating point, to decide which side of a line a point is on.
- **Edge rules.** A point on a vertical line goes to the east cell, on a horizontal line to the north cell, on a corner to the north-east cell. The two outer edges (38.5 N and 99.5 E) go to the cell south and west of them.
- **Encode.** Coordinates outside the box give `COORDINATES_OUT_OF_BOUNDS`. The response has the code, the same code formatted `XXX-XXX-XXXX`, the point, the cell bounds and the map links.
- **Decode.** The input may contain hyphens, spaces and lower case. Anything else or a wrong length gives `INVALID_DIGIPIN`. The response is the cell centre and bounds. The official decoder rejects hyphens, so the service always outputs the continuous code and uses the hyphenated form for display only.
- **Prefix.** The first 1 to 10 characters name a bigger square (a shorter prefix is a bigger square). The response gives its bounds, centre and height and width in metres.
- **Compare.** Decodes both codes, returns both points, the shared prefix and its length, and the distance between the centres. A long shared prefix means near, but near points can have a short one, so the distance is what to use for decisions.
- **Map links.** Every location response includes `lat,lng`, a `geo:` link, a Google Maps URL and an OpenStreetMap URL (`core/mapcodes.py`).

### 4.2 `/address/parse`: from free text to fields

No network call. The parse is two parts: a part that only needs lookup (PIN, state, district, city) and a part that needs language handling (the rest).

```mermaid
flowchart TD
    T["Address text"] --> L["Locator: PIN, state, district, city"]
    DIR[("PIN directory,<br/>states, districts,<br/>official city list")] --> L
    L --> REM["Remainder: the text with<br/>the matched words cut out"]
    REM --> F["Formatter: puts commas between pieces,<br/>keeps every word"]
    F --> FP["Field parser: unit, floor, landmark,<br/>street, locality"]
    L --> MG["Merge"]
    FP --> MG
    MG --> OUT["Parsed address: fields with confidence and source,<br/>formatted text, normalised text, warnings"]
```

1. **Locator.**
   - It finds the PIN code with a pattern and looks it up. An unknown PIN adds a warning and a low confidence.
   - The state is found by exact then fuzzy name match, or by a two-letter code that counts only right before the PIN or at the very end.
   - District and city are found the same way. District matches are limited to the found state or the PIN's state. An official city name counts only in a state that has a city of that name, so locality names are not turned into cities.
   - Anything missing is filled from the PIN's directory entry, with source `pincode`, and a warning is added when the text and the PIN disagree.
2. **Remainder.** The matched words are cut out and replaced by commas.
3. **Formatter.** Rewrites the remainder as comma-separated pieces (a rule-based formatter). It must keep every word. It sits behind an interface so another implementation can replace it.
4. **Field parser.** Gets the formatted remainder plus city, state and PIN, expands abbreviations (rd, nr, opp, apt, sec, blk and others), peels floor, unit and landmark off each piece, classifies what is left by keyword and gazetteer, and places anything unclassified by position at low confidence.
5. **Merge.** Lookup values win for city, district, state and PIN. A city that no official list matched is the parser's position guess, so its confidence is capped at 0.5.

The output has up to nine fields (unit, floor, street, locality, landmark, city, district, state, pincode), each `{value, confidence, source}` with source `text`, `lookup` or `pincode`. It also has `formatted` (the street, locality and landmark part with commas), `normalized` (all fields in one standard order, small to large) and `warnings`. Missing fields are left out. Confidence is a rule-based estimate, not a probability. A district or city that is in no list and has no keyword (District, Dist) is the known weak spot.

### 4.3 `/address/resolve`: from text to a DIGIPIN

```mermaid
flowchart TD
    P["Parse the address (4.2)"] --> A{"PIN in directory?"}
    A -->|yes| AR["PIN area: centre, radius from its post offices,<br/>shared DIGIPIN prefix"]
    A -->|no| D{"State and district known?"}
    D -->|yes| DB["District box: that district's PIN centres<br/>plus about 16 km"]
    D -->|no| NB["No box"]
    AR --> Q
    DB --> Q
    NB --> Q["Query ladder, most detailed first:<br/>street, locality, city, PIN"]
    Q --> G["Geocoder search, inside the box if there is one"]
    G --> F1{"Inside the box<br/>and the PIN area?"}
    F1 -->|no| Q
    F1 -->|yes| F2{"State or district contradicts<br/>the parsed address?"}
    F2 -->|yes| Q
    F2 -->|no| RK["Rank: most levels agreed,<br/>then the geocoder's importance"]
    RK --> OK["Encode the best point to a DIGIPIN"]
    Q -->|ladder used up, PIN area known| FB["Middle of the PIN area,<br/>marked as a fallback"]
    FB --> OK
    Q -->|ladder used up, no PIN area| NF["404 ADDRESS_NOT_FOUND"]
```

- **Search text goes specific to general.** The ladder is: "street, locality, city, state, PIN", then "locality, city, state, PIN", then "city, district, state", then the PIN alone. A level is skipped when the address has no value for it. The first query that returns an acceptable result wins, and that level becomes `match_level`.
- **The boundary goes general to specific.** The PIN area (or the district box) is fixed before any search, and every result must lie inside it. This is what stops a same-named place in another state from winning.
- **The state and district check.** A result is rejected when its state differs from the parsed state, or when its district is a different known district. A component the map does not give is never a contradiction, because OpenStreetMap often has no district. Survivors are ranked by how many of state, district, city and PIN area they agree with.
- **Failure mapping.** A geocoder that cannot be reached gives 502, one that is throttling gives 503, and nothing found with no PIN area gives 404.

What the response carries besides the DIGIPIN, point, bounds and map links:

| Field | Meaning |
| :--- | :--- |
| `parsed` | The parse from 4.2 |
| `geocode.match_level` | `street`, `locality`, `city` or `pincode`: how much of the address was matched. `city` means only the city was found, so the point is the middle of the city, not a doorstep |
| `geocode.query`, `display_name`, `importance`, `candidates` | What was searched, the map's name for the place, its score and how many results survived |
| `geocode.source` | `geocoder`, or `pincode_centroid` when only the PIN area centre is known |
| `geocode.area_prefix`, `inside_pin_area` | The PIN area's DIGIPIN prefix, and whether the point was checked against it |
| `geocode.confirmed` | Which of state, district, city, pincode the result agreed with |
| `clarification` | `needed`, plain-language `reasons`, `unmatched` parts of the address the map does not know, and up to five `alternatives` (each with a DIGIPIN and map links) for a person to choose from |

Clarification is needed when only the city or the PIN area was found, or when the street or locality is not in the map.

### 4.4 `/address/reverse`: from a DIGIPIN to an address hint

Decodes the code to its cell centre, then asks the geocoder for the nearest address at that point. If nothing is near, the answer is 404 `ADDRESS_NOT_FOUND`. In India OpenStreetMap is often only locality-level, so the address is a hint, never a guarantee.

### 4.5 Saved places and share links

A named place ("Sharma ji ka ghar") tied to a DIGIPIN, kept by a business for one of its users. Needs `DATABASE_URL`; without it every route answers 503 `PLACES_DISABLED`.

```mermaid
erDiagram
    saved_places ||--o{ share_links : "has"
    saved_places {
        string id PK
        string tenant "API key name of the business"
        string owner_ref "opaque id the business sends"
        string label
        string notes
        string digipin
        float latitude
        float longitude
        datetime created_at
        datetime updated_at
    }
    share_links {
        string id PK
        string place_id FK "deleted with the place"
        string token_hash "SHA-256 of the token"
        datetime created_at
        datetime expires_at
        datetime revoked_at
    }
```

- **Who owns what.** Every query is scoped by the API key's name (the tenant) and the `X-Owner-Ref` header (the business's own opaque user id, 1 to 128 characters, sent in a header so it never reaches logs). Another business, or another owner reference, gets 404.
- **Create.** Needs a label, `consent: true`, and either a `digipin` or both `latitude` and `longitude`. The other form is computed, so the row always holds both. At most 200 places per owner (409 `PLACE_LIMIT_REACHED`).
- **Read, list, change, delete.** `GET /places` lists everything for the owner and doubles as the data export. `PATCH` changes only the fields sent. `DELETE /places` erases every place and link for that owner reference.
- **Share links.** Creating one makes a random 256-bit token, stores only its SHA-256, and returns the token once. Expiry is 1 hour to 30 days (default 7 days), at most 10 live links per place, and a link can be revoked.
- **Rider read.** `GET /shared/{token}` needs no key. It returns the label, notes, DIGIPIN, point and map links, never the owner. A token that is unknown, revoked or expired gets the same 404 `SHARE_NOT_FOUND`.

### 4.6 Feedback, access notes and the outbox

`POST /api/v1/feedback` (needs `DATABASE_URL` and the consent flag) saves the raw facts about one resolved address: input text, parsed fields, server point, device reading and accuracy, final pin, drag flag. It answers 202 at once. Slow work is not done in the request.

The saved row is the outbox entry. It is written as `status = pending` in the same transaction as the facts, so a crash cannot lose it, and there is no in-memory queue to refill after a restart.

```mermaid
flowchart LR
    C[Client or confirm component] -->|POST /feedback| R[Route]
    R -->|one transaction| T[(feedback_records<br/>status pending)]
    S[Scheduler thread<br/>every FEEDBACK_POLL_MINUTES] -->|claim due rows, lease 30 min| T
    S --> P[process_record:<br/>tier, distances, field verdict,<br/>reverse check for trusted pins]
    P -->|ok| D[status done]
    P -->|geocoder down or error| F[attempts + 1,<br/>retry later]
    F -->|after 5th failure| X[status failed]
```

- **Scheduler:** one daemon thread. First poll 60 s after start, then every `FEEDBACK_POLL_MINUTES` (default 360, six hours). The same tick runs the retention purge.
- **Claiming:** `SELECT ... WHERE status = 'pending' AND next_attempt_at <= now() ... FOR UPDATE SKIP LOCKED`, then `next_attempt_at` is pushed 30 minutes ahead (a lease). A crash mid-work or a second instance cannot double-process a row.
- **Retries:** after the 1st, 2nd, 3rd and 4th failure the wait is 1 h, 6 h, 24 h, 72 h. The 5th failure sets `failed`. A geocoder outage keeps the offline results (tier, distances, verdict) and retries only the cross-check. `last_error` holds a short label, never address text.
- **Delivery:** at-least-once. Processing is idempotent (everything derived is recomputed from the stored facts).
- **Older tables:** `create_tables` adds the columns `attempts`, `next_attempt_at`, `last_error` if a table from an earlier build lacks them.
- **Access notes** (`/api/v1/access-notes`) are tenant-scoped notes keyed by DIGIPIN, with consent, per-cell and per-contributor limits and confirmations. They need no scheduler.

## 5. Geocoder providers

One interface, `geocode(query, box)` and `reverse(lat, lng)`. The service chooses a provider once at start from `GEOCODER_PROVIDER`.

| Provider | When used | Behaviour |
| :--- | :--- | :--- |
| Nominatim | Default | India only, up to 5 results, at most 1 request per second (the public server's policy), generic user agent, results cached 24 hours. The box is sent as `viewbox` with `bounded=1`, a hard limit |
| Google Geocoding | `GEOCODER_PROVIDER=google` and a key | India only, region and country filters. The box is sent as `bounds`, which only biases the answer, so the service checks the box again. Google gives no importance score, so one is derived from how exact the match is. Cache is capped under 30 days, and Google's terms do not allow its results on Leaflet or OpenStreetMap maps, which the demo uses |
| Mock | Tests | Deterministic places, honours the box, records every query and box it receives |

Both real providers map failures the same way: unreachable gives `GEOCODER_UNAVAILABLE`, throttled or out of quota gives `GEOCODER_RATE_LIMITED`, and an unreadable or denied answer gives `GEOCODER_UNAVAILABLE` without repeating the provider's message (it can name the key). The cache is in memory, keyed by the normalised query and the box, and is lost on restart.

## 6. Where data lives

| Store | Content | Written by | Lost when |
| :--- | :--- | :--- | :--- |
| Bundled files in `core/data/` | `states.json` (36 states and union territories with aliases and codes), `districts.json` (762 districts), `pincodes.json.gz` (19,299 PIN codes with state, district, post offices, a centre and a radius), `cities.json` (4,824 urban local bodies) | Offline build scripts (section 10) | Never, read-only, loaded once at start |
| In-memory | Geocoder cache, rate-limit windows, the loaded gazetteer | The running process | The process restarts, which on Render's free plan happens after idle |
| Postgres (optional) | `saved_places`, `share_links` | The places service | Only if the database is removed. Render's free Postgres expires after about 30 days, so a hosted one is needed for real use |

The core of the service is stateless: apart from saved places, nothing a caller sends is stored. Tables are created at start with no migration tool.

Data sources: the PIN directory is India Post's All India Pincode Directory (data.gov.in, Government Open Data Licence India). The city list is the Local Government Directory's municipal directory, from a GitHub dump of it (same licence), and can lag newer towns. Districts are from `iaseth/data-for-india` (MIT). Licences and cleaning notes are in `core/data/README.md`.

## 7. External calls

| To | When | What is sent | Limits and failure handling |
| :--- | :--- | :--- | :--- |
| Nominatim | `/address/resolve`, `/address/reverse` with the default provider | The search query text (place fields only) or one coordinate pair | 1 request per second, cached, 502 or 503 on failure |
| Google Geocoding API | Same routes, only when chosen | The same, plus the API key | Quota set in the Google console, same error mapping |
| Postgres | Saved places routes | Rows scoped by tenant and owner reference | `PLACES_DISABLED` if not configured |
| From the visitor's browser, not the service | Demo page | Leaflet script from unpkg, map tiles from OpenStreetMap, the device position from the browser | Not under the service's control |

Nothing else leaves the service. Address text and coordinates are never logged, and the HTTP client's own logger is silenced so a key in a URL cannot leak.

## 8. Clients

### 8.1 The demo site

Plain HTML, CSS and JavaScript in `frontend/`, served by the same service, with a Leaflet map. Three tabs:

- **Address to DIGIPIN.** Calls `/address/resolve`, then shows the DIGIPIN, the match level (with a warning for anything below street), the "Found as" name, the confirmed levels, the PIN-area prefix, the parsed fields with confidence, and the map. When `clarification.needed` it lists the reasons and the alternatives; picking one calls `/digipin/encode` for that point.
- **DIGIPIN to location.** Calls `/digipin/decode`, then asks `/address/reverse` for a nearby address as an optional hint.
- **My location.** Uses the browser position (HTTPS or localhost only) and calls `/digipin/encode`, with the rules below.

```mermaid
flowchart TD
    B["Browser position and accuracy"] --> A{"Accuracy"}
    A -->|"50 m or better"| OK["Show the DIGIPIN"]
    A -->|"50 m to 1 km"| W["Show it with a rough warning"]
    A -->|"over 1 km"| P["Show it as provisional:<br/>a network-based guess, city-level at best"]
    OK --> D["The pin can be dragged"]
    W --> D
    P --> D
    D -->|dropped| E["Encode the new point,<br/>the accuracy is cleared"]
```

Other behaviour: copy buttons for the code, `lat,lng` and the `geo:` link; links to open Google Maps or OpenStreetMap; a status line that shows error messages with the trace id; the API key kept in `sessionStorage` and asked for only when `/health` says authentication is on; and a guard so a slow answer never replaces a newer one.

### 8.2 The SDKs

Both call the same public API and expose the same ideas.

| | Python (`lockin_sdk`) | TypeScript (`lockin-sdk`) |
| :--- | :--- | :--- |
| Client | `LockinClient`, on `httpx` | `LockinClient`, on `fetch`, no runtime dependency |
| Errors | `LockinError`, `LockinConnectionError` | `LockinError` |
| Calls | `address_to_digipin`, `digipin_to_coordinates`, `encode`, `parse`, `digipin_to_address`, `digipin_prefix`, `compare` | the same set in camelCase |
| Helpers on a result | `is_approximate` (city or PIN-only match), `needs_clarification`, `confirmed`, `source`, `area_prefix` | `isApproximate`, `needsClarification`, `confirmed`, `source`, `areaPrefix` |
| Not covered | saved places routes | saved places routes |

Neither is published to PyPI or npm; both are installed from the repository folders.

### 8.3 Direct HTTP

Any backend can call the routes in section 4 with an `X-API-Key` header. Keys are issued with `scripts/make_api_key.py`, and the server stores only their SHA-256 hashes. `/docs` serves the generated OpenAPI documentation.

## 9. Rules that apply everywhere

- **Authentication.** Keys are stored as SHA-256 hashes in `API_KEYS` as `name:hash[:per_minute]` and compared in constant time, checking every key so timing does not reveal which matched. With `API_KEYS` empty, authentication is off (development only).
- **Untrusted input.** All request text has length limits (addresses 500 characters), extra fields are rejected, and request bodies are validated before any handler runs.
- **Errors.** One envelope for every failure, with stable codes (section 4).
- **Logging.** One structured line per request, no address text or coordinates, route templates instead of paths.
- **Privacy.** Saved places need consent, are private to (key name, owner reference), keep share tokens hashed, and can be erased in one call. The owner reference is opaque, so no names, phones or emails are stored.
- **CORS.** Allowed origins come from config and are never `*` in production. Allowed methods are GET, POST, PATCH and DELETE, and the headers include `X-API-Key` and `X-Owner-Ref`.
- **Configuration.** Environment variables only, read once at start (and a local `.env` that is never committed):

| Variable | Meaning | Default |
| :--- | :--- | :--- |
| `GEOCODER_PROVIDER` | `nominatim` or `google` | `nominatim` |
| `GOOGLE_MAPS_API_KEY` | Needed only for `google` | empty |
| `NOMINATIM_BASE_URL`, `NOMINATIM_USER_AGENT`, `NOMINATIM_TIMEOUT_SECONDS` | Nominatim client | public server, generic agent, 10 s |
| `GEOCODER_CACHE_SIZE`, `GEOCODER_CACHE_TTL_SECONDS` | In-memory cache | 2048 entries, 24 h |
| `DATABASE_URL` | Postgres for saved places | empty (feature off) |
| `API_KEYS` | Hashed keys with optional limits | empty (auth off) |
| `DEFAULT_RATE_LIMIT_PER_MINUTE` | For keys without their own limit | 60 |
| `CORS_ORIGINS` | Allowed browser origins | empty (CORS off) |
| `LOG_LEVEL` | Log level | INFO |

## 10. Offline pipelines: building the data and measuring the parser

None of this runs inside the service.

```mermaid
flowchart LR
    S1["India Post PIN directory CSV"] --> B1["scripts/build_pincode_data.py"] --> D1[("pincodes.json.gz")]
    S2["LGD municipal directory CSV"] --> B2["scripts/build_city_data.py"] --> D2[("cities.json")]
    S3["Districts file, iaseth/data-for-india"] --> D3[("districts.json, states.json")]
    GEN["scripts/generate_locations.py<br/>seeded generator"] --> SYN[("data/synthetic:<br/>locations, places, splits 80/10/10")]
    SYN --> ACC["tests/accuracy_report.py:<br/>precision, recall, F1 per field and group"]
    SYN --> EV["scripts/evaluate_parser.py<br/>test split only with --final"]
    REAL[("data/eval/addresses.csv:<br/>real labelled addresses, none verified yet")] --> VAL["scripts/validate_eval_set.py"]
    LEX[("data/lexicon:<br/>Hindi and Hinglish words,<br/>unreviewed, not used by the parser")]
```

The source CSVs are untrusted data and are only read, never run. The DIGIPIN tests compare against a Python port of the official JavaScript (`tests/fixtures/official_port.py`), not the official program. Parser accuracy is measured on generated addresses only; the real labelled set is still empty. `scripts/make_api_key.py` makes a key and prints its `API_KEYS` entry, and `scripts/build_report_pdf.py` builds the college report.

Tests (pytest) cover DIGIPIN encode and decode, address parsing with seeded generated addresses, the parse-and-merge pipeline, and the services with the mock geocoder. Routes, the frontend, the SDKs and live geocoders are checked by hand, with the evidence written in [tasks.md](tasks.md).

## 11. Deployment and stack

One Docker container on Render's free plan, created from `render.yaml`: FastAPI with Uvicorn serving the API and `frontend/`, at https://digipin-address-service.onrender.com (the service's first name; `render.yaml` now names it `sher-lockin`, so the address changes when the Blueprint is applied again). `API_KEYS`, `CORS_ORIGINS`, `DATABASE_URL` and `GOOGLE_MAPS_API_KEY` are set in the Render dashboard and never committed. The free plan sleeps when idle, so the first request after a pause is slow, and the cache and rate-limit counters reset on restart.

Stack: Python 3.12 or newer (tried on 3.14), FastAPI, Pydantic, `uv`, `ruff`, pytest, `httpx` for outbound calls, SQLAlchemy 2 with psycopg 3 for the optional Postgres. Frontend: plain HTML, CSS and JavaScript with Leaflet. SDKs: Python on `httpx`, TypeScript on `fetch`.

## 12. Feature to module map

| Feature | Where it lives |
| :--- | :--- |
| DIGIPIN encode, decode, edge rules | `core/digipin.py`, `services/digipin_service.py` |
| Prefix area and compare | `services/digipin_service.py` |
| Map links | `core/mapcodes.py` |
| States, districts, PIN directory, official city list | `core/data/`, `core/address/reference.py`, `core/address/gazetteer.py` |
| Address parser, two-part pipeline | `core/address/locator.py`, `formatter.py`, `parser.py`, `pipeline.py` |
| Geocoder interface, Nominatim, Google, mock, cache | `providers/` |
| Resolve, reverse, PIN area, search box, state and district check, clarification | `services/address_service.py` |
| App, error envelope, trace id, logs | `main.py`, `api/errors.py`, `api/middleware.py`, `logging_config.py` |
| API keys and rate limits | `api/security.py`, `scripts/make_api_key.py` |
| Saved places and share links | `api/places_routes.py`, `services/places_service.py`, `storage/` |
| Demo site, My location, rough-location rules | `frontend/` |
| SDKs | `sdks/python`, `sdks/typescript` |
| Deployment | `Dockerfile`, `render.yaml` |
| Datasets, accuracy report, tests | `scripts/`, `data/`, `tests/` |
| College report | `scripts/build_report_pdf.py`, `docs/` |
