from __future__ import annotations

from typing import Any, Dict, Optional

import httpx

from digipin_sdk.errors import DigipinConnectionError, DigipinError
from digipin_sdk.models import (
    AddressResult,
    Bounds,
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


def _parsed(data: Dict[str, Any]) -> ParsedAddress:
    fields = {
        name: ParsedField(value=item["value"], confidence=item["confidence"])
        for name, item in data.items()
        if isinstance(item, dict)
    }
    return ParsedAddress(fields=fields, warnings=list(data.get("warnings", [])))


class DigipinClient:
    """Client for the DIGIPIN Address Service.

    >>> client = DigipinClient("http://localhost:8000", api_key="...")
    >>> client.digipin_to_coordinates("39J49LL8T4").map.google_maps_url
    """

    def __init__(
        self,
        base_url: str,
        api_key: Optional[str] = None,
        timeout: float = 15.0,
        client: Optional[httpx.Client] = None,
    ) -> None:
        headers = {"User-Agent": "digipin-sdk-python/0.1.0"}
        if api_key:
            headers["X-API-Key"] = api_key
        self._owns_client = client is None
        self._http = client or httpx.Client(
            base_url=base_url.rstrip("/") + "/api/v1", headers=headers, timeout=timeout
        )

    def close(self) -> None:
        if self._owns_client:
            self._http.close()

    def __enter__(self) -> "DigipinClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _post(self, path: str, body: Dict[str, Any]) -> Dict[str, Any]:
        try:
            response = self._http.post(path, json=body)
        except httpx.HTTPError as exc:
            raise DigipinConnectionError(f"could not reach the service: {exc}") from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400:
            retry = response.headers.get("Retry-After")
            raise DigipinError(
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

        Check `result.match_level` (or `result.is_approximate`): "city" means only the city
        was found, so the point is approximate.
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
