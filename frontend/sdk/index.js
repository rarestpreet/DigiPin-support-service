/** Client for the sher-lockin. Works in Node 18+ and in browsers (uses fetch). */
/** The service answered with an error. `code` is stable, for example INVALID_DIGIPIN. */
export class LockinError extends Error {
    constructor(code, message, status, traceId, details, 
    /** seconds, set when the code is RATE_LIMITED */
    retryAfter) {
        super(`${code}: ${message}`);
        this.code = code;
        this.status = status;
        this.traceId = traceId;
        this.details = details;
        this.retryAfter = retryAfter;
        this.name = "LockinError";
    }
}
function bounds(b) {
    return {
        minLatitude: b.min_latitude,
        maxLatitude: b.max_latitude,
        minLongitude: b.min_longitude,
        maxLongitude: b.max_longitude,
    };
}
function mapLinks(m) {
    return {
        coordinates: m.coordinates,
        geoUri: m.geo_uri,
        googleMapsUrl: m.google_maps_url,
        openStreetMapUrl: m.openstreetmap_url,
    };
}
function coordinates(d) {
    return {
        digipin: d.digipin,
        formatted: d.formatted,
        latitude: d.latitude,
        longitude: d.longitude,
        bounds: bounds(d.bounds),
        map: mapLinks(d.map),
    };
}
function parsed(d) {
    const fields = {};
    for (const [name, item] of Object.entries(d)) {
        if (name !== "warnings" && item && typeof item === "object") {
            fields[name] = item;
        }
    }
    return { fields, warnings: d.warnings ?? [] };
}
export class LockinClient {
    constructor(baseUrl, options = {}) {
        this.base = baseUrl.replace(/\/+$/, "") + "/api/v1";
        this.apiKey = options.apiKey;
        this.timeoutMs = options.timeoutMs ?? 15000;
        this.fetchImpl = options.fetch ?? ((...args) => fetch(...args));
    }
    async post(path, body) {
        return this.request("POST", path, body);
    }
    async request(method, path, body, ownerRef, query) {
        const headers = {};
        if (body !== undefined)
            headers["Content-Type"] = "application/json";
        if (this.apiKey)
            headers["X-API-Key"] = this.apiKey;
        if (ownerRef)
            headers["X-Owner-Ref"] = ownerRef;
        const qs = query
            ? "?" + new URLSearchParams(Object.entries(query).map(([k, v]) => [k, String(v)])).toString()
            : "";
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), this.timeoutMs);
        let response;
        try {
            response = await this.fetchImpl(this.base + path + qs, {
                method,
                headers,
                body: body === undefined ? undefined : JSON.stringify(body),
                signal: controller.signal,
            });
        }
        catch (err) {
            throw new LockinError("CONNECTION_ERROR", `could not reach the service: ${String(err)}`, 0);
        }
        finally {
            clearTimeout(timer);
        }
        let data = {};
        try {
            data = await response.json();
        }
        catch {
            /* empty or non-JSON body */
        }
        if (!response.ok) {
            const retry = response.headers.get("Retry-After");
            throw new LockinError(data.code ?? "HTTP_ERROR", data.message ?? `the service answered with status ${response.status}`, response.status, data.traceId, data.details, retry && /^\d+$/.test(retry) ? Number(retry) : undefined);
        }
        return data;
    }
    /**
     * Find the location of an address and return its DIGIPIN, with map-ready strings.
     * Check `matchLevel` / `isApproximate`: "city" means only the city was found.
     */
    async addressToDigipin(address) {
        const d = await this.post("/address/resolve", { address });
        const level = d.geocode.match_level;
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
                alternatives: d.clarification.alternatives.map((a) => ({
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
    async digipinToCoordinates(digipin) {
        return coordinates(await this.post("/digipin/decode", { digipin }));
    }
    /** Convert coordinates (inside India's DIGIPIN box) to a DIGIPIN. */
    async encode(latitude, longitude) {
        return coordinates(await this.post("/digipin/encode", { latitude, longitude }));
    }
    /** Split an address into fields without any map lookup. */
    async parse(address) {
        return parsed(await this.post("/address/parse", { address }));
    }
    /** Nearest known address for a DIGIPIN. A hint, not a guarantee. */
    async digipinToAddress(digipin) {
        const d = await this.post("/address/reverse", { digipin });
        return {
            ...coordinates(d),
            address: d.address.display_name,
            addressComponents: d.address.components,
        };
    }
    /** The square named by the first `level` characters of a DIGIPIN (default: all given). */
    async digipinPrefix(digipin, level) {
        const body = { digipin };
        if (level !== undefined)
            body.level = level;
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
    async compare(a, b) {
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
    savePlace(ownerRef, input) {
        return this.request("POST", "/places", placeBody(input), ownerRef);
    }
    listPlaces(ownerRef) {
        return this.request("GET", "/places", undefined, ownerRef);
    }
    getPlace(ownerRef, placeId) {
        return this.request("GET", `/places/${placeId}`, undefined, ownerRef);
    }
    updatePlace(ownerRef, placeId, changes) {
        return this.request("PATCH", `/places/${placeId}`, placeBody(changes), ownerRef);
    }
    async deletePlace(ownerRef, placeId) {
        await this.request("DELETE", `/places/${placeId}`, undefined, ownerRef);
    }
    /** Delete every place and share link for this owner. Returns how many places. */
    async erasePlaces(ownerRef) {
        return (await this.request("DELETE", "/places", undefined, ownerRef)).deleted;
    }
    /** Make a read-only link for a rider. The token in the result is shown only once. */
    sharePlace(ownerRef, placeId, expiresInHours = 168) {
        return this.request("POST", `/places/${placeId}/shares`, { expires_in_hours: expiresInHours }, ownerRef);
    }
    listShares(ownerRef, placeId) {
        return this.request("GET", `/places/${placeId}/shares`, undefined, ownerRef);
    }
    async revokeShare(ownerRef, placeId, shareId) {
        await this.request("DELETE", `/places/${placeId}/shares/${shareId}`, undefined, ownerRef);
    }
    /** What a rider sees for a share token. */
    sharedPlace(token) {
        return this.request("GET", `/shared/${token}`);
    }
    // ---- feedback on a resolved address
    /**
     * Report what the person confirmed or corrected. Answers at once with status "pending".
     * `parsed` is the fields as the API returned them, `correctedFields` every field the person
     * reviewed with the value they kept or typed. A field that differs counts as a correction.
     */
    sendFeedback(ownerRef, input) {
        const body = {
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
        const optional = {
            match_level: input.matchLevel,
            server_latitude: input.serverLatitude,
            server_longitude: input.serverLongitude,
            device_latitude: input.deviceLatitude,
            device_longitude: input.deviceLongitude,
            accuracy_m: input.accuracyM,
        };
        for (const [k, v] of Object.entries(optional))
            if (v !== undefined && v !== null)
                body[k] = v;
        return this.request("POST", "/feedback", body, ownerRef);
    }
    listFeedback(ownerRef) {
        return this.request("GET", "/feedback", undefined, ownerRef);
    }
    async deleteFeedback(ownerRef, recordId) {
        await this.request("DELETE", `/feedback/${recordId}`, undefined, ownerRef);
    }
    async eraseFeedback(ownerRef) {
        return (await this.request("DELETE", "/feedback", undefined, ownerRef)).deleted;
    }
    // ---- courier access notes keyed by DIGIPIN
    /** Add an entrance or access note ("rear gate, guard needs a call"). No personal details. */
    addNote(contributorRef, input) {
        const body = { text: input.text, kind: input.kind ?? "other", consent: input.consent };
        if (input.digipin !== undefined)
            body.digipin = input.digipin;
        if (input.latitude !== undefined)
            body.latitude = input.latitude;
        if (input.longitude !== undefined)
            body.longitude = input.longitude;
        return this.request("POST", "/access-notes", body, contributorRef);
    }
    /** Notes at or around a DIGIPIN. Level 10 is the exact cell, 9 about 15 m, 8 about 60 m. */
    findNotes(digipin, level = 9) {
        return this.request("GET", "/access-notes", undefined, undefined, { digipin, level });
    }
    confirmNote(contributorRef, noteId) {
        return this.request("POST", `/access-notes/${noteId}/confirm`, undefined, contributorRef);
    }
    async deleteNote(contributorRef, noteId) {
        await this.request("DELETE", `/access-notes/${noteId}`, undefined, contributorRef);
    }
    async eraseNotes(contributorRef) {
        return (await this.request("DELETE", "/access-notes", undefined, contributorRef)).deleted;
    }
}
function placeBody(input) {
    const body = {};
    for (const [k, v] of Object.entries(input))
        if (v !== undefined)
            body[k] = v;
    return body;
}
