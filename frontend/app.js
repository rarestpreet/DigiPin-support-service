(function () {
  "use strict";
  var API = (window.DIGIPIN_API_BASE || "") + "/api/v1";
  var $ = function (id) { return document.getElementById(id); };
  var map = null, layer = null;

  var FIELD_LABELS = {
    unit: "Unit", floor: "Floor", street: "Street", locality: "Locality", landmark: "Landmark",
    city: "City", district: "District", state: "State", pincode: "PIN code"
  };
  var LEVEL_TEXT = {
    street: "Street level: the street was found.",
    locality: "Locality level: the street was not found, the locality was.",
    city: "City level only: the point is approximate, not a doorstep.",
    pincode: "PIN code area only: the point is approximate."
  };

  function el(tag, text, cls) {
    var node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }

  function setStatus(text, isError) {
    var s = $("status");
    s.textContent = text || "";
    s.className = "status" + (isError ? " error" : "");
  }

  function api(path, body) {
    var headers = { "Content-Type": "application/json" };
    var key = $("apikey").value.trim();
    if (key) { headers["X-API-Key"] = key; sessionStorage.setItem("digipin_key", key); }
    return fetch(API + path, { method: "POST", headers: headers, body: JSON.stringify(body) })
      .then(function (r) {
        return r.json().then(function (data) {
          if (!r.ok) {
            var e = new Error(data.message || "request failed");
            e.code = data.code; e.traceId = data.traceId; e.status = r.status;
            throw e;
          }
          return data;
        });
      });
  }

  function describeError(e) {
    if (!e.code) return "Could not reach the service. Check your connection and try again.";
    var extra = e.traceId ? " (trace " + e.traceId + ")" : "";
    if (e.code === "MISSING_API_KEY" || e.code === "INVALID_API_KEY") {
      $("key-row").hidden = false;
      return "An API key is needed. Enter it below and try again." + extra;
    }
    return e.message + extra;
  }

  function copy(text, button) {
    var done = function () {
      var old = button.textContent;
      button.textContent = "Copied";
      setTimeout(function () { button.textContent = old; }, 1200);
    };
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(done);
  }

  function copyButton(label, text) {
    var b = el("button", label);
    b.type = "button";
    b.addEventListener("click", function () { copy(text, b); });
    return b;
  }

  function linkButton(label, href) {
    var a = el("a", label);
    a.href = href; a.target = "_blank"; a.rel = "noopener noreferrer";
    return a;
  }

  function drawMap(point) {
    if (typeof L === "undefined") return;
    if (!map) {
      map = L.map("map");
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19, attribution: "&copy; OpenStreetMap contributors"
      }).addTo(map);
      layer = L.layerGroup().addTo(map);
    }
    layer.clearLayers();
    var b = point.bounds;
    var box = L.latLngBounds([b.min_latitude, b.min_longitude], [b.max_latitude, b.max_longitude]);
    L.rectangle(box, { color: "#0b5cad", weight: 2, fillOpacity: 0.25 }).addTo(layer);
    L.circleMarker([point.latitude, point.longitude], { radius: 5, color: "#b3261e" }).addTo(layer);
    map.setView([point.latitude, point.longitude], 18);
    setTimeout(function () { map.invalidateSize(); }, 50);
  }

  function row(dl, term, value, cls) {
    dl.appendChild(el("dt", term));
    dl.appendChild(el("dd", value, cls));
  }

  function render(point, extra) {
    $("result").hidden = false;
    $("out-code").textContent = point.digipin;
    $("out-formatted").textContent = point.formatted;

    var kv = $("out-kv");
    kv.textContent = "";
    row(kv, "Latitude", String(point.latitude));
    row(kv, "Longitude", String(point.longitude));
    row(kv, "Cell", "about 3.8 m × 3.8 m");
    if (extra.geocode) {
      var g = extra.geocode;
      row(kv, "Match", LEVEL_TEXT[g.match_level] || g.match_level,
          g.match_level === "street" ? "" : "match-warn");
      row(kv, "Found as", g.display_name);
      if (g.area_prefix) {
        row(kv, "PIN code area", "DIGIPIN prefix " + g.area_prefix +
            (g.source === "pincode_centroid" ? " (middle of the area, nothing more exact was found)" : " (the point lies inside it)"));
      }
    }
    if (extra.parsed && extra.parsed.normalized) row(kv, "Tidied address", extra.parsed.normalized);
    if (extra.hint) row(kv, "Nearby address", extra.hint);

    var links = $("out-links");
    links.textContent = "";
    links.appendChild(copyButton("Copy DIGIPIN", point.digipin));
    links.appendChild(copyButton("Copy lat,lng", point.map.coordinates));
    links.appendChild(copyButton("Copy geo: link", point.map.geo_uri));
    links.appendChild(linkButton("Open in Google Maps", point.map.google_maps_url));
    links.appendChild(linkButton("Open in OpenStreetMap", point.map.openstreetmap_url));

    var body = $("out-parsed").querySelector("tbody");
    body.textContent = "";
    var any = false;
    if (extra.parsed) {
      Object.keys(FIELD_LABELS).forEach(function (name) {
        var f = extra.parsed[name];
        if (!f) return;
        any = true;
        var tr = el("tr");
        tr.appendChild(el("td", FIELD_LABELS[name]));
        tr.appendChild(el("td", f.value));
        tr.appendChild(el("td", Math.round(f.confidence * 100) + "%"));
        body.appendChild(tr);
      });
    }
    renderClarification(extra.clarification);
    $("out-parsed").hidden = !any;
    $("parsed-title").hidden = !any;
    drawMap(point);
  }

  function renderClarification(c) {
    var box = $("clarify");
    var reasons = $("clarify-reasons"), list = $("clarify-list");
    reasons.textContent = "";
    list.textContent = "";
    if (!c || !c.needed) { box.hidden = true; return; }
    box.hidden = false;
    c.reasons.forEach(function (r) { reasons.appendChild(el("li", r)); });
    c.alternatives.forEach(function (alt) {
      var li = el("li");
      var pick = el("button", "Use this");
      pick.type = "button";
      pick.addEventListener("click", function () {
        api("/digipin/decode", { digipin: alt.digipin })
          .then(function (point) {
            render(point, { hint: alt.display_name });
            setStatus("Showing your choice. The DIGIPIN of that place is " + alt.digipin + ".");
          })
          .catch(function (e) { setStatus(describeError(e), true); });
      });
      li.appendChild(el("span", alt.display_name + " (" + alt.digipin + ") "));
      li.appendChild(pick);
      list.appendChild(li);
    });
  }

  function busy(form, on) {
    form.querySelector("button[type=submit]").disabled = on;
    if (on) setStatus("Working...");
  }

  $("form-address").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var form = ev.target;
    busy(form, true);
    api("/address/resolve", { address: $("address").value })
      .then(function (d) { setStatus(""); render(d, { parsed: d.parsed, geocode: d.geocode, clarification: d.clarification }); })
      .catch(function (e) { setStatus(describeError(e), true); })
      .then(function () { busy(form, false); if ($("status").textContent === "Working...") setStatus(""); });
  });

  $("form-code").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var form = ev.target, code = $("digipin").value;
    busy(form, true);
    api("/digipin/decode", { digipin: code })
      .then(function (point) {
        setStatus("");
        render(point, {});
        return api("/address/reverse", { digipin: code })
          .then(function (r) { render(point, { hint: r.address.display_name }); })
          .catch(function () { /* the address hint is optional */ });
      })
      .catch(function (e) { setStatus(describeError(e), true); })
      .then(function () { busy(form, false); if ($("status").textContent === "Working...") setStatus(""); });
  });

  document.querySelectorAll(".tabs button").forEach(function (tab) {
    tab.addEventListener("click", function () {
      document.querySelectorAll(".tabs button").forEach(function (t) {
        t.setAttribute("aria-selected", String(t === tab));
      });
      $("form-address").hidden = tab.dataset.tab !== "address";
      $("form-code").hidden = tab.dataset.tab !== "code";
      setStatus("");
    });
  });

  var saved = sessionStorage.getItem("digipin_key");
  if (saved) $("apikey").value = saved;
  fetch(API + "/health").then(function (r) { return r.json(); }).then(function (h) {
    if (h.auth_required) $("key-row").hidden = false;
  }).catch(function () { /* the demo still works if the check fails */ });
})();
