from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx

from lockin_sdk.errors import LockinConnectionError, LockinError
from lockin_sdk.models import (
    AddressResult,
    Alternative,
    Area,
    Bounds,
    Clarification,
    Comparison,
    Coordinates,
    MapLinks,
    ParsedAddress,
    ParsedField,
    ReverseResult,
)


def _coordinates_kwargs(data: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "digipin": data["digipin"],
        "formatted": data["formatted"],
        "latitude": data["latitude"],
        "longitude": data["longitude"],
        "bounds": Bounds(**data["bounds"]),
        "map": MapLinks(**data["map"]),
    }


def _clarification(data: Dict[str, Any]) -> Clarification:
    return Clarification(
        needed=bool(data["needed"]),
        reasons=list(data["reasons"]),
        unmatched=list(data["unmatched"]),
        alternatives=[
            Alternative(
                display_name=a["display_name"],
                digipin=a["digipin"],
                latitude=a["latitude"],
                longitude=a["longitude"],
                map=MapLinks(**a["map"]),
                importance=a.get("importance"),
            )
            for a in data["alternatives"]
        ],
    )


def _parsed(data: Dict[str, Any]) -> ParsedAddress:
    fields = {
        name: ParsedField(value=item["value"], confidence=item["confidence"])
        for name, item in data.items()
        if isinstance(item, dict)
    }
    return ParsedAddress(fields=fields, warnings=list(data.get("warnings", [])))


class LockinClient:
    """Client for the sher-lockin.

    >>> client = LockinClient("http://localhost:8000", api_key="...")
    >>> client.digipin_to_coordinates("39J49LL8T4").map.google_maps_url
    """

    def __init__(
        self,
        base_url: str,
        api_key: Optional[str] = None,
        timeout: float = 15.0,
        client: Optional[httpx.Client] = None,
    ) -> None:
        headers = {"User-Agent": "lockin-sdk-python/0.1.0"}
        if api_key:
            headers["X-API-Key"] = api_key
        self._owns_client = client is None
        self._http = client or httpx.Client(
            base_url=base_url.rstrip("/") + "/api/v1", headers=headers, timeout=timeout
        )

    def close(self) -> None:
        if self._owns_client:
            self._http.close()

    def __enter__(self) -> "LockinClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _post(self, path: str, body: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", path, body)

    def _request(
        self,
        method: str,
        path: str,
        body: Optional[Dict[str, Any]] = None,
        owner_ref: Optional[str] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> Any:
        headers = {"X-Owner-Ref": owner_ref} if owner_ref else None
        try:
            response = self._http.request(
                method, path, json=body, params=params, headers=headers
            )
        except httpx.HTTPError as exc:
            raise LockinConnectionError(f"could not reach the service: {exc}") from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400:
            retry = response.headers.get("Retry-After")
            raise LockinError(
                code=data.get("code", "HTTP_ERROR"),
                message=data.get(
                    "message", f"the service answered with status {response.status_code}"
                ),
                status=response.status_code,
                trace_id=data.get("traceId"),
                details=data.get("details"),
                retry_after=int(retry) if retry and retry.isdigit() else None,
            )
        return data

    def address_to_digipin(self, address: str) -> AddressResult:
        """Find the location of an address and return its DIGIPIN, with map-ready strings.

        Check `result.needs_clarification`: when True, show `result.clarification.reasons`
        and let the person pick from `result.clarification.alternatives`. `match_level`
        "city" means only the city was found, so the point is approximate.
        """
        data = self._post("/address/resolve", {"address": address})
        geocode = data["geocode"]
        return AddressResult(
            **_coordinates_kwargs(data),
            parsed=_parsed(data["parsed"]),
            match_level=geocode["match_level"],
            query=geocode["query"],
            found_as=geocode["display_name"],
            candidates=geocode["candidates"],
            clarification=_clarification(data["clarification"]),
            source=geocode.get("source", "geocoder"),
            area_prefix=geocode.get("area_prefix"),
            inside_pin_area=geocode.get("inside_pin_area"),
            confirmed=list(geocode.get("confirmed") or []),
            formatted_address=data["parsed"].get("formatted"),
            normalized_address=data["parsed"].get("normalized"),
        )

    def digipin_to_coordinates(self, digipin: str) -> Coordinates:
        """Decode a DIGIPIN to the centre of its cell, with map-ready strings."""
        return Coordinates(
            **_coordinates_kwargs(self._post("/digipin/decode", {"digipin": digipin}))
        )

    def encode(self, latitude: float, longitude: float) -> Coordinates:
        """Convert coordinates (inside India's DIGIPIN box) to a DIGIPIN."""
        data = self._post("/digipin/encode", {"latitude": latitude, "longitude": longitude})
        return Coordinates(**_coordinates_kwargs(data))

    def parse(self, address: str) -> ParsedAddress:
        """Split an address into fields without any map lookup."""
        return _parsed(self._post("/address/parse", {"address": address}))

    def digipin_to_address(self, digipin: str) -> ReverseResult:
        """Nearest known address for a DIGIPIN. A hint, not a guarantee."""
        data = self._post("/address/reverse", {"digipin": digipin})
        return ReverseResult(
            **_coordinates_kwargs(data),
            address=data["address"]["display_name"],
            address_components=data["address"]["components"],
        )

    def digipin_prefix(self, digipin: str, level: Optional[int] = None) -> Area:
        """The square named by the first `level` characters of a DIGIPIN (default: all given).

        A shorter prefix is a bigger square, for example 6 characters is about 1 km.
        """
        body: Dict[str, Any] = {"digipin": digipin}
        if level is not None:
            body["level"] = level
        data = self._post("/digipin/prefix", body)
        return Area(
            prefix=data["prefix"],
            level=data["level"],
            bounds=Bounds(**data["bounds"]),
            center_latitude=data["center_latitude"],
            center_longitude=data["center_longitude"],
            height_m=data["height_m"],
            width_m=data["width_m"],
            map=MapLinks(**data["map"]),
        )

    def compare(self, a: str, b: str) -> Comparison:
        """Shared prefix and distance (metres) between two DIGIPINs."""
        data = self._post("/digipin/compare", {"a": a, "b": b})
        return Comparison(
            first=Coordinates(**_coordinates_kwargs(data["first"])),
            second=Coordinates(**_coordinates_kwargs(data["second"])),
            common_prefix=data["common_prefix"],
            common_length=data["common_length"],
            distance_m=data["distance_m"],
        )

    # ---- saved places (needs DATABASE_URL on the server). Results are the JSON as returned.
    # owner_ref is your own opaque user id: no names, phone numbers or emails.

    def save_place(
        self,
        owner_ref: str,
        label: str,
        *,
        digipin: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        notes: Optional[str] = None,
        consent: bool,
    ) -> Dict[str, Any]:
        """Save a named place. `consent` must be True: the person agreed to this being stored."""
        body: Dict[str, Any] = {"label": label, "consent": consent}
        _put_location(body, digipin, latitude, longitude)
        if notes is not None:
            body["notes"] = notes
        return self._request("POST", "/places", body, owner_ref)

    def list_places(self, owner_ref: str) -> List[Dict[str, Any]]:
        """Everything stored for this owner (also the data export)."""
        return self._request("GET", "/places", owner_ref=owner_ref)

    def get_place(self, owner_ref: str, place_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/places/{place_id}", owner_ref=owner_ref)

    def update_place(self, owner_ref: str, place_id: str, **changes: Any) -> Dict[str, Any]:
        """Change label, notes, or the pin (digipin, or latitude and longitude)."""
        return self._request("PATCH", f"/places/{place_id}", changes, owner_ref)

    def delete_place(self, owner_ref: str, place_id: str) -> None:
        self._request("DELETE", f"/places/{place_id}", owner_ref=owner_ref)

    def erase_places(self, owner_ref: str) -> int:
        """Delete every place and share link for this owner. Returns how many places."""
        return self._request("DELETE", "/places", owner_ref=owner_ref)["deleted"]

    def share_place(
        self, owner_ref: str, place_id: str, expires_in_hours: int = 168
    ) -> Dict[str, Any]:
        """Make a read-only link for a rider. The token in the result is shown only once."""
        body = {"expires_in_hours": expires_in_hours}
        return self._request("POST", f"/places/{place_id}/shares", body, owner_ref)

    def list_shares(self, owner_ref: str, place_id: str) -> List[Dict[str, Any]]:
        return self._request("GET", f"/places/{place_id}/shares", owner_ref=owner_ref)

    def revoke_share(self, owner_ref: str, place_id: str, share_id: str) -> None:
        self._request("DELETE", f"/places/{place_id}/shares/{share_id}", owner_ref=owner_ref)

    def shared_place(self, token: str) -> Dict[str, Any]:
        """What a rider sees for a share token."""
        return self._request("GET", f"/shared/{token}")

    # ---- feedback on a resolved address

    def send_feedback(
        self,
        owner_ref: str,
        *,
        consent: bool,
        input_text: str,
        final_latitude: float,
        final_longitude: float,
        at_address: bool,
        dragged: bool,
        parsed: Optional[Dict[str, str]] = None,
        corrected_fields: Optional[Dict[str, str]] = None,
        match_level: Optional[str] = None,
        server_latitude: Optional[float] = None,
        server_longitude: Optional[float] = None,
        device_latitude: Optional[float] = None,
        device_longitude: Optional[float] = None,
        accuracy_m: Optional[float] = None,
        device_type: str = "unknown",
        purpose: str = "production",
    ) -> Dict[str, Any]:
        """Report what the person confirmed or corrected. Answers at once with status pending.

        `parsed` is the fields as the API returned them, `corrected_fields` every field the person
        reviewed with the value they kept or typed. A field that differs counts as a correction.
        """
        body: Dict[str, Any] = {
            "consent": consent,
            "purpose": purpose,
            "input_text": input_text,
            "parsed": parsed or {},
            "corrected_fields": corrected_fields or {},
            "final_latitude": final_latitude,
            "final_longitude": final_longitude,
            "at_address": at_address,
            "dragged": dragged,
            "device_type": device_type,
        }
        optional = {
            "match_level": match_level,
            "server_latitude": server_latitude,
            "server_longitude": server_longitude,
            "device_latitude": device_latitude,
            "device_longitude": device_longitude,
            "accuracy_m": accuracy_m,
        }
        body.update({k: v for k, v in optional.items() if v is not None})
        return self._request("POST", "/feedback", body, owner_ref)

    def list_feedback(self, owner_ref: str) -> List[Dict[str, Any]]:
        return self._request("GET", "/feedback", owner_ref=owner_ref)

    def delete_feedback(self, owner_ref: str, record_id: str) -> None:
        self._request("DELETE", f"/feedback/{record_id}", owner_ref=owner_ref)

    def erase_feedback(self, owner_ref: str) -> int:
        return self._request("DELETE", "/feedback", owner_ref=owner_ref)["deleted"]

    # ---- courier access notes keyed by DIGIPIN

    def add_note(
        self,
        contributor_ref: str,
        text: str,
        *,
        kind: str = "other",
        digipin: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        consent: bool,
    ) -> Dict[str, Any]:
        """Add an entrance or access note ("rear gate, guard needs a call"). No personal details."""
        body: Dict[str, Any] = {"text": text, "kind": kind, "consent": consent}
        _put_location(body, digipin, latitude, longitude)
        return self._request("POST", "/access-notes", body, contributor_ref)

    def find_notes(self, digipin: str, level: int = 9) -> List[Dict[str, Any]]:
        """Notes at or around a DIGIPIN. Level 10 is the exact cell, 9 about 15 m, 8 about 60 m."""
        return self._request(
            "GET", "/access-notes", params={"digipin": digipin, "level": level}
        )

    def confirm_note(self, contributor_ref: str, note_id: str) -> Dict[str, Any]:
        return self._request("POST", f"/access-notes/{note_id}/confirm", owner_ref=contributor_ref)

    def delete_note(self, contributor_ref: str, note_id: str) -> None:
        self._request("DELETE", f"/access-notes/{note_id}", owner_ref=contributor_ref)

    def erase_notes(self, contributor_ref: str) -> int:
        return self._request("DELETE", "/access-notes", owner_ref=contributor_ref)["deleted"]


def _put_location(
    body: Dict[str, Any],
    digipin: Optional[str],
    latitude: Optional[float],
    longitude: Optional[float],
) -> None:
    if digipin is not None:
        body["digipin"] = digipin
    if latitude is not None:
        body["latitude"] = latitude
    if longitude is not None:
        body["longitude"] = longitude
