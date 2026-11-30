// Run against a local server after `npm run build`:  node examples/basic.mjs
// Set DIGIPIN_URL and DIGIPIN_API_KEY if your server is elsewhere or needs a key.
import { DigipinClient, DigipinError } from "../dist/index.js";

const client = new DigipinClient(process.env.DIGIPIN_URL ?? "http://localhost:8000", {
  apiKey: process.env.DIGIPIN_API_KEY,
});

// DIGIPIN to coordinates, with strings that open in a map
const place = await client.digipinToCoordinates("39J49LL8T4");
console.log("lat,lng      ", place.map.coordinates);
console.log("geo link     ", place.map.geoUri);
console.log("google maps  ", place.map.googleMapsUrl);

// Address to DIGIPIN
try {
  const found = await client.addressToDigipin("Dak Bhawan, Sansad Marg, New Delhi, Delhi 110001");
  console.log("digipin      ", found.formatted, "| matched at", found.matchLevel);
  if (found.isApproximate) console.log("note: only the", found.matchLevel, "was found, the point is approximate");
} catch (err) {
  if (err instanceof DigipinError) console.log("error", err.code, err.message, "trace", err.traceId);
  else throw err;
}
