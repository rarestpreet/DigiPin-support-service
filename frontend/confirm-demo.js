// Reference client for the embeddable confirm component (F34). The component itself lives in the
// TypeScript SDK (sdks/typescript/src/confirm.ts); `npm run build:demo` copies its build to ./sdk/.
import { LockinClient } from "./sdk/index.js";
import { mountConfirm } from "./sdk/confirm.js";

const $ = (id) => document.getElementById(id);
let last = null;
let handle = null;

function ownerRef() {
  // an opaque id for this browser tab. A real business would send its own user id.
  try {
    let id = sessionStorage.getItem("lockin_demo_owner");
    if (!id) {
      id = "demo-" + Math.random().toString(36).slice(2, 10);
      sessionStorage.setItem("lockin_demo_owner", id);
    }
    return id;
  } catch {
    return "demo-anonymous";
  }
}

function reset() {
  if (handle) handle.destroy();
  handle = null;
  $("confirm-box").textContent = "";
  $("confirm-consent").checked = false;
  $("confirm-start").disabled = true;
}

document.addEventListener("lockin:resolved", (ev) => {
  last = ev.detail;
  reset();
  $("confirm").hidden = false;
});

$("confirm-consent").addEventListener("change", (ev) => {
  $("confirm-start").disabled = !ev.target.checked;
});

$("confirm-start").addEventListener("click", () => {
  if (!last || !$("confirm-consent").checked) return;
  const key = $("apikey").value.trim();
  const client = new LockinClient(window.LOCKIN_API_BASE || "", key ? { apiKey: key } : {});
  if (handle) handle.destroy();
  $("confirm-start").disabled = true;
  handle = mountConfirm($("confirm-box"), {
    client,
    ownerRef: ownerRef(),
    consent: true, // the checkbox above is this demo's consent screen
    result: last,
    leaflet: window.L,
    onCancel: reset,
    onError: (err) => {
      const msg = err && err.code === "PLACES_DISABLED"
        ? "Feedback is not enabled on this server (it needs a database)."
        : err && err.message ? err.message : "Could not send.";
      $("confirm-box").appendChild(Object.assign(document.createElement("p"), { textContent: msg, className: "status error" }));
    },
  });
});
