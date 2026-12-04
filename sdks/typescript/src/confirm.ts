/**
 * Embeddable "confirm this address" component (F34).
 *
 * The business app resolves an address, then mounts this component so the person can check the
 * result. It asks, in order:
 *   1. are the parsed fields right? (a wrong field is corrected on the spot, not only flagged)
 *   2. are you at this address? (if yes: use the device location and show how accurate it is)
 *   3. is the pin on the exact spot? (drag it; a Leaflet map is used when you pass `leaflet`)
 * and then sends the facts with `client.sendFeedback`. The business shows its own consent screen
 * and passes `consent: true`; the component never sends anything without it.
 *
 * Plain DOM, no framework, no dependency. All text goes in with textContent, never innerHTML.
 */

import type { FeedbackAccepted, LockinClient } from "./index.js";

const FIELDS: [string, string][] = [
  ["unit", "Flat or house"],
  ["floor", "Floor"],
  ["street", "Street"],
  ["locality", "Locality"],
  ["landmark", "Landmark"],
  ["city", "City"],
  ["district", "District"],
  ["state", "State"],
  ["pincode", "PIN code"],
];

/** Above this the device reading is a network guess (IP or Wi-Fi), city-level at best. */
export const ROUGH_ACCURACY_M = 1000;
/** Above this the pin may be a few DIGIPIN cells off. */
export const WARN_ACCURACY_M = 50;

export interface ConfirmResult {
  /** the text the person typed */
  inputText: string;
  /** the fields as the API returned them: field name to value */
  parsed: Record<string, string>;
  matchLevel?: string;
  /** the point the service found */
  latitude: number;
  longitude: number;
}

export interface ConfirmOptions {
  client: LockinClient;
  /** your own opaque user id, never a name, phone number or email */
  ownerRef: string;
  /** must be true: show your own consent screen first */
  consent: boolean;
  result: ConfirmResult;
  /** the Leaflet global (window.L). Without it the pin is edited as two numbers */
  leaflet?: any;
  /** "calibration" marks records collected on purpose by the team (F37) */
  purpose?: "production" | "calibration";
  onDone?: (accepted: FeedbackAccepted) => void;
  onCancel?: () => void;
  onError?: (error: unknown) => void;
}

export interface ConfirmHandle {
  destroy(): void;
}

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  text?: string,
  cls?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function guessDeviceType(): "phone" | "tablet" | "laptop" | "unknown" {
  const ua = typeof navigator === "undefined" ? "" : navigator.userAgent;
  if (/iPad|Tablet/i.test(ua)) return "tablet";
  if (/Mobi|Android|iPhone/i.test(ua)) return "phone";
  return ua ? "laptop" : "unknown";
}

export function mountConfirm(container: HTMLElement, opts: ConfirmOptions): ConfirmHandle {
  if (!opts.consent) throw new Error("consent must be true: show your own consent screen first");

  const { result } = opts;
  // the state the person builds up
  let atAddress: boolean | null = null;
  let dragged = false;
  let device: { lat: number; lng: number; accuracy: number } | null = null;
  let pin = { lat: result.latitude, lng: result.longitude };
  let map: any = null;
  let marker: any = null;
  let destroyed = false;

  container.textContent = "";
  const root = el("div", undefined, "lockin-confirm");
  root.setAttribute("role", "group");
  root.setAttribute("aria-label", "Confirm this address");
  container.appendChild(root);
  const status = el("p", "", "lockin-confirm-status");
  status.setAttribute("aria-live", "polite");

  // ---- step 1: fields
  const fieldsBox = el("div", undefined, "lockin-confirm-step");
  fieldsBox.appendChild(el("h4", "1. Are these details right?"));
  fieldsBox.appendChild(el("p", "Change anything that is wrong. Leave a box empty if it does not apply."));
  const inputs: Record<string, HTMLInputElement> = {};
  for (const [name, label] of FIELDS) {
    const row = el("label", undefined, "lockin-confirm-row");
    row.appendChild(el("span", label));
    const input = el("input");
    input.type = "text";
    input.maxLength = 200;
    input.value = result.parsed[name] ?? "";
    inputs[name] = input;
    row.appendChild(input);
    fieldsBox.appendChild(row);
  }

  // ---- step 2: are you at this address
  const hereBox = el("div", undefined, "lockin-confirm-step");
  hereBox.appendChild(el("h4", "2. Are you at this address right now?"));
  const hereButtons = el("div", undefined, "lockin-confirm-buttons");
  const yes = el("button", "Yes, I am here");
  const no = el("button", "No");
  yes.type = no.type = "button";
  hereButtons.append(yes, no);
  hereBox.appendChild(hereButtons);

  // ---- step 3: the pin
  const pinBox = el("div", undefined, "lockin-confirm-step");
  pinBox.hidden = true;
  pinBox.appendChild(el("h4", "3. Is the pin on the exact spot?"));
  const accuracyNote = el("p", "", "lockin-confirm-accuracy");
  const locate = el("button", "Use my location");
  locate.type = "button";
  const mapBox = el("div", undefined, "lockin-confirm-map");
  mapBox.style.height = "240px";
  const latInput = el("input");
  const lngInput = el("input");
  latInput.type = lngInput.type = "number";
  latInput.step = lngInput.step = "0.000001";
  latInput.setAttribute("aria-label", "Latitude");
  lngInput.setAttribute("aria-label", "Longitude");
  const coords = el("div", undefined, "lockin-confirm-coords");
  coords.append(latInput, lngInput);
  pinBox.append(accuracyNote, locate, mapBox, coords);

  const send = el("button", "Send confirmation");
  send.type = "button";
  send.disabled = true;
  const cancel = el("button", "Cancel");
  cancel.type = "button";
  const actions = el("div", undefined, "lockin-confirm-buttons");
  actions.append(send, cancel);

  root.append(fieldsBox, hereBox, pinBox, actions, status);

  function setPin(lat: number, lng: number, byUser: boolean): void {
    pin = { lat, lng };
    if (byUser) dragged = true;
    latInput.value = lat.toFixed(6);
    lngInput.value = lng.toFixed(6);
    if (marker) marker.setLatLng([lat, lng]);
  }

  function describeAccuracy(): void {
    if (!device) {
      accuracyNote.textContent = "No device reading. Drag the pin to the exact spot.";
    } else if (device.accuracy > ROUGH_ACCURACY_M) {
      accuracyNote.textContent =
        `Your device is only sure to about ${(device.accuracy / 1000).toFixed(1)} km. This is a ` +
        "network-based guess, city-level at best. Drag the pin to your real spot.";
    } else if (device.accuracy > WARN_ACCURACY_M) {
      accuracyNote.textContent =
        `Your device is sure to about ${Math.round(device.accuracy)} m. Drag the pin to the exact spot.`;
    } else {
      accuracyNote.textContent = `Your device is sure to about ${Math.round(device.accuracy)} m.`;
    }
  }

  function startMap(): void {
    const L = opts.leaflet;
    if (!L) {
      mapBox.hidden = true; // no map library: the two number boxes are the editor
      return;
    }
    if (!map) {
      map = L.map(mapBox).setView([pin.lat, pin.lng], 18);
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "© OpenStreetMap contributors",
      }).addTo(map);
      marker = L.marker([pin.lat, pin.lng], { draggable: true }).addTo(map);
      marker.on("dragend", () => {
        const p = marker.getLatLng();
        setPin(p.lat, p.lng, true);
      });
    }
    setTimeout(() => map.invalidateSize(), 50);
  }

  function showPinStep(): void {
    pinBox.hidden = false;
    setPin(pin.lat, pin.lng, false);
    describeAccuracy();
    startMap();
    send.disabled = false;
  }

  yes.addEventListener("click", () => {
    atAddress = true;
    hereButtons.hidden = true;
    hereBox.appendChild(el("p", "Thanks. Now the exact spot."));
    showPinStep();
  });
  no.addEventListener("click", () => {
    atAddress = false;
    hereButtons.hidden = true;
    hereBox.appendChild(el("p", "That is fine. Your corrections to the details still help."));
    send.disabled = false;
  });

  locate.addEventListener("click", () => {
    if (typeof navigator === "undefined" || !navigator.geolocation || window.isSecureContext === false) {
      status.textContent = "Location needs a secure (HTTPS) page. Drag the pin instead.";
      return;
    }
    status.textContent = "Finding your location...";
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        if (destroyed) return;
        device = { lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy: pos.coords.accuracy };
        status.textContent = "";
        setPin(device.lat, device.lng, false);
        if (map) map.setView([device.lat, device.lng], 18);
        describeAccuracy();
      },
      () => {
        status.textContent = "Could not get your location. Drag the pin instead.";
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 },
    );
  });

  function onCoordsEdited(): void {
    const lat = Number(latInput.value);
    const lng = Number(lngInput.value);
    if (Number.isFinite(lat) && Number.isFinite(lng) && Math.abs(lat) <= 90 && Math.abs(lng) <= 180) {
      setPin(lat, lng, true);
      if (map) map.setView([lat, lng]);
    }
  }
  latInput.addEventListener("change", onCoordsEdited);
  lngInput.addEventListener("change", onCoordsEdited);

  send.addEventListener("click", async () => {
    if (atAddress === null) return;
    send.disabled = true;
    status.textContent = "Sending...";
    // every field the person saw: the value they kept or typed. A cleared value is a correction.
    const corrected: Record<string, string> = {};
    for (const [name] of FIELDS) {
      const value = (inputs[name]?.value ?? "").trim();
      if (value || result.parsed[name]) corrected[name] = value;
    }
    try {
      const accepted = await opts.client.sendFeedback(opts.ownerRef, {
        consent: true,
        purpose: opts.purpose,
        inputText: result.inputText,
        parsed: result.parsed,
        correctedFields: corrected,
        matchLevel: result.matchLevel,
        serverLatitude: result.latitude,
        serverLongitude: result.longitude,
        deviceLatitude: device?.lat,
        deviceLongitude: device?.lng,
        accuracyM: device?.accuracy,
        finalLatitude: atAddress ? pin.lat : result.latitude,
        finalLongitude: atAddress ? pin.lng : result.longitude,
        atAddress,
        dragged: atAddress ? dragged : false,
        deviceType: guessDeviceType(),
      });
      if (destroyed) return;
      status.textContent = "Thank you. Your confirmation was saved.";
      opts.onDone?.(accepted);
    } catch (err) {
      if (destroyed) return;
      status.textContent = "Could not send. Please try again.";
      send.disabled = false;
      opts.onError?.(err);
    }
  });

  cancel.addEventListener("click", () => {
    opts.onCancel?.();
  });

  return {
    destroy() {
      destroyed = true;
      if (map) map.remove();
      container.textContent = "";
    },
  };
}
