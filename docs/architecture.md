# Architecture

Everything below is built (verified 2026-11-30) except where marked *planned*. Rules behind the layers: [design.md](design.md). Reasons for the choices: [decision_summary.md](decision_summary.md).

## 1. System context

```mermaid
flowchart LR
    Visitor[Visitor browser] -->|HTTPS| FE[frontend: static HTML/CSS/JS]
    FE -->|fetch /api/v1| API[FastAPI service]
    SDK[SDKs: Python, JavaScript/TypeScript] -->|HTTPS /api/v1 with X-API-Key| API
    API -->|forward and reverse geocode, max 1 req/s| NOM[(Nominatim, OpenStreetMap)]
    API --- CACHE[(in-process cache)]
```

The service is stateless and has no database. The frontend is an advertisement and live demo; it calls the same public API as the SDKs. Trust boundary: everything left of the API is untrusted input. Nominatim is an external dependency that can fail or throttle us. FastAPI also serves the static `frontend/` folder, so one process runs everything. Requests are authenticated by an API key guard (`api/security.py`) and rate limited per key, in memory.

## 2. Layers

```mermaid
flowchart TB
    R[api: routers] --> S[services]
    S --> C[core: digipin, parser, reference data]
    S --> P[providers: Geocoder interface]
    P --> N[NominatimGeocoder]
    P --> M[MockGeocoder - tests]
    R --> SC[schemas]
```

`core` has no I/O, which is what makes it fully testable. `providers` hides Nominatim behind an interface, so the mock replaces it in tests and a self-hosted instance replaces it later with config only.

## 3. Flow: resolve address to DIGIPIN

```mermaid
sequenceDiagram
    participant Client
    participant API as api/router
    participant Svc as services
    participant Core as core
    participant Geo as Geocoder
    Client->>API: POST /address/resolve (text)
    API->>Svc: resolve(text)
    Svc->>Core: parse(text)
    Core-->>Svc: fields + confidence
    Svc->>Geo: geocode(cleaned address)
    Geo-->>Svc: candidates (lat, lon)
    Svc->>Core: encode(lat, lon)
    Core-->>Svc: DIGIPIN
    Svc-->>API: result
    API-->>Client: 200 fields, coordinates, DIGIPIN
```

Failure path: geocoder empty gives 404 `ADDRESS_NOT_FOUND`, geocoder error gives 502, rate limit gives 503 (see [design.md](design.md) section 5).

### 3a. Inside the parse step: two parts

The address is split into a part that needs only lookup and a part that needs language handling.

```mermaid
flowchart TD
    T[Address text] --> L[Part 1: locator<br/>PIN, state, district, city<br/>exact then fuzzy lookup]
    G[(India Post PIN directory<br/>19,299 PIN codes)] --> L
    L -->|fills missing fields from the PIN| P1[city, district, state, PIN<br/>source: lookup or pincode]
    L -->|text left over| R[Part 2: remainder]
    R --> F[Formatter<br/>rules now, ML model later<br/>adds commas]
    F --> P[Field parser<br/>unit, floor, street, locality, landmark]
    P --> M[Merge]
    P1 --> M
    M --> O[Parsed address<br/>+ normalized form + warnings]
```

### 3b. Inside resolve: narrowing with the PIN area

```mermaid
flowchart TD
    A[Parsed address] --> B{PIN in directory?}
    B -->|yes| C[PIN area:<br/>centre and radius from post offices<br/>shared DIGIPIN prefix, e.g. 4P3K]
    B -->|no| D[No area check]
    C --> E[Search street, then locality,<br/>then city, then PIN]
    D --> E
    E --> F{Result inside<br/>the PIN area?}
    F -->|yes| G[Accept, DIGIPIN of the point]
    F -->|no, try less detail| E
    F -->|nothing left| H[Middle of the PIN area<br/>match_level pincode, source pincode_centroid]
```

A result outside the PIN area is rejected, so a place with a similar name in another state cannot win. Without a PIN the check is skipped.

## 4. Flow: reverse (DIGIPIN to address)

```mermaid
sequenceDiagram
    participant Client
    participant Svc as services
    participant Core as core
    participant Geo as Geocoder
    Client->>Svc: POST /address/reverse (digipin)
    Svc->>Core: decode(digipin)
    Core-->>Svc: cell centre (lat, lon)
    Svc->>Geo: reverse(lat, lon)
    Geo-->>Svc: nearest address
    Svc-->>Client: DIGIPIN, centre, address hint
```

The address is a hint: OpenStreetMap in India is often locality-level, not house-level.

## 5. Data and storage

Bundled read-only data: states, districts and the PIN directory (`core/data/pincodes.json.gz`, built by `scripts/build_pincode_data.py`). The directory comes from India Post via data.gov.in under the Government Open Data Licence, India.

No tables, so no ER diagram. Read-only reference files (Indian states, districts, abbreviations) are loaded at start. Geocoder results sit in an in-memory cache, lost on restart. If persistence is added later, add the ER diagram here in the same change.

## 6. Deployment (*planned*, not done)

One container or process: FastAPI with Uvicorn, serving the API and `frontend/`. Configuration by environment variables. Public Nominatim for demos, self-hosted Nominatim for real use. Hosting is not decided.

## 7. Tech stack

Python 3.12+ (tried on 3.14), FastAPI, Pydantic, `uv`, `ruff`, pytest, `httpx` for outbound calls. Frontend: plain HTML, CSS, JavaScript, Leaflet (loaded from unpkg) for the demo map. SDKs: Python (`httpx`) and TypeScript (`fetch`, no runtime dependencies).
