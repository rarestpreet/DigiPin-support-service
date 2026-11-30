/** Client for the DIGIPIN Address Service. Works in Node 18+ and in browsers (uses fetch). */

export interface MapLinks {
  /** "lat,lng", pastes into most map search boxes */
  coordinates: string;
  /** geo:lat,lng, opens the map app on phones */
  geoUri: string;
  googleMapsUrl: string;
  openStreetMapUrl: string;
}

export interface Bounds {
  minLatitude: number;
  maxLatitude: number;
  minLongitude: number;
  maxLongitude: number;
}

/** A DIGIPIN and the point it stands for (the cell centre when decoded). */
export interface Coordinates {
  /** 10 characters, no separators */
  digipin: string;
  /** for example 39J-49L-L8T4 */
  formatted: string;
  latitude: number;
  longitude: number;
  /** the cell, about 3.8 m x 3.8 m */
  bounds: Bounds;
  map: MapLinks;
}

export type FieldName =
  | "unit"
  | "floor"
  | "street"
  | "locality"
  | "landmark"
  | "city"
  | "district"
  | "state"
  | "pincode";

export interface ParsedField {
  value: string;
  /** 0 to 1 */
  confidence: number;
}

export interface ParsedAddress {
  /** Fields found in the text. Missing fields are absent. */
  fields: Partial<Record<FieldName, ParsedField>>;
  warnings: string[];
}

/** How much of the address the map matched. */
export type MatchLevel = "street" | "locality" | "city" | "pincode";

export interface AddressResult extends Coordinates {
  parsed: ParsedAddress;
  matchLevel: MatchLevel;
  /** true when only the city or PIN code area was found, so the point is approximate */
  isApproximate: boolean;
  /** what was sent to the map search */
  query: string;
  /** the map's name for the place it found */
  foundAs: string;
  candidates: number;
}

export interface ReverseResult extends Coordinates {
  /** nearest known address, a hint and not a guarantee */
  address: string;
  addressComponents: Record<string, string>;
}

/** The service answered with an error. `code` is stable, for example INVALID_DIGIPIN. */
export class DigipinError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status: number,
    readonly traceId?: string,
    readonly details?: unknown,
    /** seconds, set when the code is RATE_LIMITED */
    readonly retryAfter?: number,
  ) {
    super(`${code}: ${message}`);
    this.name = "DigipinError";
  }
}

export interface ClientOptions {
  /** Only needed if the server requires a key. */
  apiKey?: string;
  /** Default 15000. */
  timeoutMs?: number;
  /** Supply your own fetch (for tests, or older runtimes). */
  fetch?: typeof fetch;
}

/* eslint-disable @typescript-eslint/no-explicit-any */
type Json = any;

function coordinates(d: Json): Coordinates {
  return {
    digipin: d.digipin,
    formatted: d.formatted,
    latitude: d.latitude,
    longitude: d.longitude,
    bounds: {
      minLatitude: d.bounds.min_latitude,
      maxLatitude: d.bounds.max_latitude,
      minLongitude: d.bounds.min_longitude,
      maxLongitude: d.bounds.max_longitude,
    },
    map: {
      coordinates: d.map.coordinates,
      geoUri: d.map.geo_uri,
      googleMapsUrl: d.map.google_maps_url,
      openStreetMapUrl: d.map.openstreetmap_url,
    },
  };
}

function parsed(d: Json): ParsedAddress {
  const fields: ParsedAddress["fields"] = {};
  for (const [name, item] of Object.entries(d)) {
    if (name !== "warnings" && item && typeof item === "object") {
      fields[name as FieldName] = item as ParsedField;
    }
  }
  return { fields, warnings: d.warnings ?? [] };
}

export class DigipinClient {
  private readonly base: string;
  private readonly apiKey?: string;
  private readonly timeoutMs: number;
  private readonly fetchImpl: typeof fetch;

  constructor(baseUrl: string, options: ClientOptions = {}) {
    this.base = baseUrl.replace(/\/+$/, "") + "/api/v1";
    this.apiKey = options.apiKey;
    this.timeoutMs = options.timeoutMs ?? 15000;
    this.fetchImpl = options.fetch ?? ((...args) => fetch(...args));
  }

  private async post(path: string, body: unknown): Promise<Json> {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (this.apiKey) headers["X-API-Key"] = this.apiKey;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);
    let response: Response;
    try {
      response = await this.fetchImpl(this.base + path, {
        method: "POST",
        headers,
        body: JSON.stringify(body),
        signal: controller.signal,
      });
    } catch (err) {
      throw new DigipinError("CONNECTION_ERROR", `could not reach the service: ${String(err)}`, 0);
    } finally {
      clearTimeout(timer);
    }
    let data: Json = {};
    try {
      data = await response.json();
    } catch {
      /* empty or non-JSON body */
    }
    if (!response.ok) {
      const retry = response.headers.get("Retry-After");
      throw new DigipinError(
        data.code ?? "HTTP_ERROR",
        data.message ?? `the service answered with status ${response.status}`,
        response.status,
        data.traceId,
        data.details,
        retry && /^\d+$/.test(retry) ? Number(retry) : undefined,
      );
    }
    return data;
  }

  /**
   * Find the location of an address and return its DIGIPIN, with map-ready strings.
   * Check `matchLevel` / `isApproximate`: "city" means only the city was found.
   */
  async addressToDigipin(address: string): Promise<AddressResult> {
    const d = await this.post("/address/resolve", { address });
    const level = d.geocode.match_level as MatchLevel;
    return {
      ...coordinates(d),
      parsed: parsed(d.parsed),
      matchLevel: level,
      isApproximate: level === "city" || level === "pincode",
      query: d.geocode.query,
      foundAs: d.geocode.display_name,
      candidates: d.geocode.candidates,
    };
  }

  /** Decode a DIGIPIN to the centre of its cell, with map-ready strings. */
  async digipinToCoordinates(digipin: string): Promise<Coordinates> {
    return coordinates(await this.post("/digipin/decode", { digipin }));
  }

  /** Convert coordinates (inside India's DIGIPIN box) to a DIGIPIN. */
  async encode(latitude: number, longitude: number): Promise<Coordinates> {
    return coordinates(await this.post("/digipin/encode", { latitude, longitude }));
  }

  /** Split an address into fields without any map lookup. */
  async parse(address: string): Promise<ParsedAddress> {
    return parsed(await this.post("/address/parse", { address }));
  }

  /** Nearest known address for a DIGIPIN. A hint, not a guarantee. */
  async digipinToAddress(digipin: string): Promise<ReverseResult> {
    const d = await this.post("/address/reverse", { digipin });
    return {
      ...coordinates(d),
      address: d.address.display_name,
      addressComponents: d.address.components,
    };
  }
}
