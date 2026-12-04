/** Client for the sher-lockin. Works in Node 18+ and in browsers (uses fetch). */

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

/** Another place found for the same address search. */
export interface Alternative {
  displayName: string;
  importance: number | null;
  digipin: string;
  latitude: number;
  longitude: number;
  map: MapLinks;
}

/** Whether a person should confirm the location before it is used. */
export interface Clarification {
  needed: boolean;
  /** plain language, safe to show to a user */
  reasons: string[];
  /** parts of the address the map did not know */
  unmatched: string[];
  /** other places found for the same search, best first. Empty when not needed. */
  alternatives: Alternative[];
}

/** The square named by a DIGIPIN prefix. */
export interface Area {
  prefix: string;
  level: number;
  bounds: Bounds;
  centerLatitude: number;
  centerLongitude: number;
  heightM: number;
  widthM: number;
  map: MapLinks;
}

export interface Comparison {
  first: Coordinates;
  second: Coordinates;
  commonPrefix: string;
  commonLength: number;
  /** between the two cell centres, in metres */
  distanceM: number;
}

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
  /** true when a person should confirm the location, see `clarification.reasons` */
  needsClarification: boolean;
  clarification: Clarification;
  /** "geocoder", or "pincode_centroid" when only the PIN code area centre is known */
  source: string;
  /** DIGIPIN prefix of the PIN code area, when the PIN is known */
  areaPrefix: string | null;
  /** true when the point was checked against that area */
  insidePinArea: boolean | null;
  /** levels the result agreed with: state, district, city, pincode */
  confirmed: string[];
  /** the street and locality part, rewritten with commas */
  formattedAddress: string | null;
  /** all fields in one standard order */
  normalizedAddress: string | null;
}

export interface ReverseResult extends Coordinates {
  /** nearest known address, a hint and not a guarantee */
  address: string;
  addressComponents: Record<string, string>;
}

/** The service answered with an error. `code` is stable, for example INVALID_DIGIPIN. */
export class LockinError extends Error {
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
    this.name = "LockinError";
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

function bounds(b: Json): Bounds {
  return {
    minLatitude: b.min_latitude,
    maxLatitude: b.max_latitude,
    minLongitude: b.min_longitude,
    maxLongitude: b.max_longitude,
  };
}

function mapLinks(m: Json): MapLinks {
  return {
    coordinates: m.coordinates,
    geoUri: m.geo_uri,
    googleMapsUrl: m.google_maps_url,
    openStreetMapUrl: m.openstreetmap_url,
  };
}

function coordinates(d: Json): Coordinates {
  return {
    digipin: d.digipin,
    formatted: d.formatted,
    latitude: d.latitude,
    longitude: d.longitude,
    bounds: bounds(d.bounds),
    map: mapLinks(d.map),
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

export class LockinClient {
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
    return this.request("POST", path, body);
  }

  private async request(
    method: string,
    path: string,
    body?: unknown,
    ownerRef?: string,
    query?: Record<string, string | number>,
  ): Promise<Json> {
    const headers: Record<string, string> = {};
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (this.apiKey) headers["X-API-Key"] = this.apiKey;
    if (ownerRef) headers["X-Owner-Ref"] = ownerRef;
    const qs = query
      ? "?" + new URLSearchParams(Object.entries(query).map(([k, v]) => [k, String(v)])).toString()
      : "";
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);
    let response: Response;
    try {
      response = await this.fetchImpl(this.base + path + qs, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: controller.signal,
      });
    } catch (err) {
      throw new LockinError("CONNECTION_ERROR", `could not reach the service: ${String(err)}`, 0);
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
      throw new LockinError(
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
      source: d.geocode.source ?? "geocoder",
      areaPrefix: d.geocode.area_prefix ?? null,
      insidePinArea: d.geocode.inside_pin_area ?? null,
      confirmed: d.geocode.confirmed ?? [],
      formattedAddress: d.parsed.formatted ?? null,
      normalizedAddress: d.parsed.normalized ?? null,
      needsClarification: Boolean(d.clarification.needed),
      clarification: {
        needed: Boolean(d.clarification.needed),
        reasons: d.clarification.reasons,
        unmatched: d.clarification.unmatched,
        alternatives: d.clarification.alternatives.map((a: Json) => ({
          displayName: a.display_name,
          importance: a.importance ?? null,
          digipin: a.digipin,
          latitude: a.latitude,
          longitude: a.longitude,
          map: mapLinks(a.map),
        })),
      },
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

  /** The square named by the first `level` characters of a DIGIPIN (default: all given). */
  async digipinPrefix(digipin: string, level?: number): Promise<Area> {
    const body: Json = { digipin };
    if (level !== undefined) body.level = level;
    const d = await this.post("/digipin/prefix", body);
    return {
      prefix: d.prefix,
      level: d.level,
      bounds: bounds(d.bounds),
      centerLatitude: d.center_latitude,
      centerLongitude: d.center_longitude,
      heightM: d.height_m,
      widthM: d.width_m,
      map: mapLinks(d.map),
    };
  }

  /** Shared prefix and distance in metres between two DIGIPINs. */
  async compare(a: string, b: string): Promise<Comparison> {
    const d = await this.post("/digipin/compare", { a, b });
    return {
      first: coordinates(d.first),
      second: coordinates(d.second),
      commonPrefix: d.common_prefix,
      commonLength: d.common_length,
      distanceM: d.distance_m,
    };
  }

  // ---- saved places (needs DATABASE_URL on the server). Results are the JSON as returned.
  // ownerRef is your own opaque user id: no names, phone numbers or emails.

  /** Save a named place. `consent` must be true: the person agreed to this being stored. */
  savePlace(ownerRef: string, input: PlaceInput): Promise<Json> {
    return this.request("POST", "/places", placeBody(input), ownerRef);
  }
  listPlaces(ownerRef: string): Promise<Json[]> {
    return this.request("GET", "/places", undefined, ownerRef) as Promise<Json[]>;
  }
  getPlace(ownerRef: string, placeId: string): Promise<Json> {
    return this.request("GET", `/places/${placeId}`, undefined, ownerRef);
  }
  updatePlace(ownerRef: string, placeId: string, changes: Partial<PlaceInput>): Promise<Json> {
    return this.request("PATCH", `/places/${placeId}`, placeBody(changes), ownerRef);
  }
  async deletePlace(ownerRef: string, placeId: string): Promise<void> {
    await this.request("DELETE", `/places/${placeId}`, undefined, ownerRef);
  }
  /** Delete every place and share link for this owner. Returns how many places. */
  async erasePlaces(ownerRef: string): Promise<number> {
    return (await this.request("DELETE", "/places", undefined, ownerRef)).deleted;
  }
  /** Make a read-only link for a rider. The token in the result is shown only once. */
  sharePlace(ownerRef: string, placeId: string, expiresInHours = 168): Promise<Json> {
    return this.request("POST", `/places/${placeId}/shares`, { expires_in_hours: expiresInHours }, ownerRef);
  }
  listShares(ownerRef: string, placeId: string): Promise<Json[]> {
    return this.request("GET", `/places/${placeId}/shares`, undefined, ownerRef) as Promise<Json[]>;
  }
  async revokeShare(ownerRef: string, placeId: string, shareId: string): Promise<void> {
    await this.request("DELETE", `/places/${placeId}/shares/${shareId}`, undefined, ownerRef);
  }
  /** What a rider sees for a share token. */
  sharedPlace(token: string): Promise<Json> {
    return this.request("GET", `/shared/${token}`);
  }

  // ---- feedback on a resolved address

  /**
   * Report what the person confirmed or corrected. Answers at once with status "pending".
   * `parsed` is the fields as the API returned them, `correctedFields` every field the person
   * reviewed with the value they kept or typed. A field that differs counts as a correction.
   */
  sendFeedback(ownerRef: string, input: FeedbackInput): Promise<FeedbackAccepted> {
    const body: Json = {
      consent: input.consent,
      purpose: input.purpose ?? "production",
      input_text: input.inputText,
      parsed: input.parsed ?? {},
      corrected_fields: input.correctedFields ?? {},
      final_latitude: input.finalLatitude,
      final_longitude: input.finalLongitude,
      at_address: input.atAddress,
      dragged: input.dragged,
      device_type: input.deviceType ?? "unknown",
    };
    const optional: Json = {
      match_level: input.matchLevel,
      server_latitude: input.serverLatitude,
      server_longitude: input.serverLongitude,
      device_latitude: input.deviceLatitude,
      device_longitude: input.deviceLongitude,
      accuracy_m: input.accuracyM,
    };
    for (const [k, v] of Object.entries(optional)) if (v !== undefined && v !== null) body[k] = v;
    return this.request("POST", "/feedback", body, ownerRef) as Promise<FeedbackAccepted>;
  }
  listFeedback(ownerRef: string): Promise<Json[]> {
    return this.request("GET", "/feedback", undefined, ownerRef) as Promise<Json[]>;
  }
  async deleteFeedback(ownerRef: string, recordId: string): Promise<void> {
    await this.request("DELETE", `/feedback/${recordId}`, undefined, ownerRef);
  }
  async eraseFeedback(ownerRef: string): Promise<number> {
    return (await this.request("DELETE", "/feedback", undefined, ownerRef)).deleted;
  }

  // ---- courier access notes keyed by DIGIPIN

  /** Add an entrance or access note ("rear gate, guard needs a call"). No personal details. */
  addNote(contributorRef: string, input: NoteInput): Promise<Json> {
    const body: Json = { text: input.text, kind: input.kind ?? "other", consent: input.consent };
    if (input.digipin !== undefined) body.digipin = input.digipin;
    if (input.latitude !== undefined) body.latitude = input.latitude;
    if (input.longitude !== undefined) body.longitude = input.longitude;
    return this.request("POST", "/access-notes", body, contributorRef);
  }
  /** Notes at or around a DIGIPIN. Level 10 is the exact cell, 9 about 15 m, 8 about 60 m. */
  findNotes(digipin: string, level = 9): Promise<Json[]> {
    return this.request("GET", "/access-notes", undefined, undefined, { digipin, level }) as Promise<Json[]>;
  }
  confirmNote(contributorRef: string, noteId: string): Promise<Json> {
    return this.request("POST", `/access-notes/${noteId}/confirm`, undefined, contributorRef);
  }
  async deleteNote(contributorRef: string, noteId: string): Promise<void> {
    await this.request("DELETE", `/access-notes/${noteId}`, undefined, contributorRef);
  }
  async eraseNotes(contributorRef: string): Promise<number> {
    return (await this.request("DELETE", "/access-notes", undefined, contributorRef)).deleted;
  }
}

export interface PlaceInput {
  label: string;
  notes?: string;
  digipin?: string;
  latitude?: number;
  longitude?: number;
  /** must be true: the person agreed to this being stored */
  consent?: boolean;
}

function placeBody(input: Partial<PlaceInput>): Json {
  const body: Json = {};
  for (const [k, v] of Object.entries(input)) if (v !== undefined) body[k] = v;
  return body;
}

export interface FeedbackInput {
  consent: boolean;
  inputText: string;
  finalLatitude: number;
  finalLongitude: number;
  atAddress: boolean;
  dragged: boolean;
  parsed?: Record<string, string>;
  correctedFields?: Record<string, string>;
  matchLevel?: string;
  serverLatitude?: number;
  serverLongitude?: number;
  deviceLatitude?: number;
  deviceLongitude?: number;
  accuracyM?: number;
  deviceType?: "phone" | "tablet" | "laptop" | "unknown";
  purpose?: "production" | "calibration";
}

export interface FeedbackAccepted {
  id: string;
  status: string;
}

export interface NoteInput {
  text: string;
  kind?: "entrance" | "gate" | "access" | "parking" | "warning" | "other";
  digipin?: string;
  latitude?: number;
  longitude?: number;
  consent: boolean;
}
