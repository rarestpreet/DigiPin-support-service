# digipin-sdk (JavaScript / TypeScript)

Client for the DIGIPIN Address Service. Node 18 or newer, or any browser. No runtime dependencies.

```bash
cd sdks/typescript && npm install && npm run build   # from this repository
```

```ts
import { DigipinClient } from "digipin-sdk";

const client = new DigipinClient("https://your-host", { apiKey: "..." }); // apiKey only if needed

// Address to DIGIPIN
const r = await client.addressToDigipin("Flat 302, Sector 62, Noida, Uttar Pradesh 201301");
r.digipin;        // 10 characters
r.matchLevel;     // "street" | "locality" | "city" | "pincode": how much of the address matched
r.isApproximate;  // true when only the city or PIN area was found
r.parsed.fields.city?.value;

// DIGIPIN to coordinates, with strings that open in a map
const c = await client.digipinToCoordinates("39J49LL8T4");
c.latitude; c.longitude;
c.map.coordinates;      // "28.622793,77.213049"
c.map.geoUri;           // "geo:28.622793,77.213049"
c.map.googleMapsUrl;
c.map.openStreetMapUrl;
```

Other calls: `encode(lat, lng)`, `parse(address)`, `digipinToAddress(digipin)` (nearest address, a hint only).

Errors throw `DigipinError` with `code` (for example `INVALID_DIGIPIN`, `ADDRESS_NOT_FOUND`, `RATE_LIMITED`, `CONNECTION_ERROR`), `message`, `status`, `traceId` and, for rate limits, `retryAfter` in seconds.

In a browser the service must list your site in `CORS_ORIGINS`. Do not put a real API key in public web pages.
