"""Nominatim (OpenStreetMap) geocoder.

Follows the public usage policy: at most one request per second, an identifying User-Agent,
and every result cached. The public server is for demos; point NOMINATIM_BASE_URL at a
self-hosted instance for real use.
"""

from __future__ import annotations

import httpx

from lockin_api.core.address.reference import norm
from lockin_api.core.errors import GeocoderRateLimited, GeocoderUnavailable
from lockin_api.providers.base import GeoBox, GeocodeCandidate, ReverseResult
from lockin_api.providers.cache import MinIntervalLimiter, TTLCache


class NominatimGeocoder:
    def __init__(
        self,
        base_url: str,
        user_agent: str,
        timeout: float = 10.0,
        min_interval: float = 1.0,
        cache_size: int = 2048,
        cache_ttl: float = 86400.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._client = client or httpx.Client(
            timeout=timeout, headers={"User-Agent": user_agent, "Accept-Language": "en"}
        )
        self._limiter = MinIntervalLimiter(min_interval)
        self._cache = TTLCache(cache_size, cache_ttl)

    def _get(self, path: str, params: dict[str, str | int]):
        self._limiter.wait()
        try:
            response = self._client.get(f"{self._base}{path}", params=params)
        except httpx.HTTPError as exc:
            raise GeocoderUnavailable("the geocoder could not be reached") from exc
        if response.status_code in (429, 503):
            raise GeocoderRateLimited("the geocoder is rate limiting requests, retry shortly")
        if response.status_code != 200:
            raise GeocoderUnavailable(f"the geocoder answered with status {response.status_code}")
        try:
            return response.json()
        except ValueError as exc:
            raise GeocoderUnavailable("the geocoder returned an unreadable answer") from exc

    def geocode(self, query: str, bounds: GeoBox | None = None) -> list[GeocodeCandidate]:
        key = ("search", norm(query), bounds)
        hit, cached = self._cache.get(key)
        if hit:
            return cached
        params: dict[str, str | int] = {
            "q": query,
            "format": "jsonv2",
            "addressdetails": 1,
            "limit": 5,
            "countrycodes": "in",
        }
        if bounds:  # viewbox is left,top,right,bottom; bounded=1 makes it a hard limit
            params["viewbox"] = (
                f"{bounds.min_lon},{bounds.max_lat},{bounds.max_lon},{bounds.min_lat}"
            )
            params["bounded"] = 1
        data = self._get("/search", params)
        candidates = [
            GeocodeCandidate(
                latitude=float(item["lat"]),
                longitude=float(item["lon"]),
                display_name=item.get("display_name", ""),
                importance=item.get("importance"),
                components=item.get("address", {}),
            )
            for item in data
        ]
        self._cache.put(key, candidates)
        return candidates

    def reverse(self, latitude: float, longitude: float) -> ReverseResult | None:
        key = ("reverse", round(latitude, 5), round(longitude, 5))
        hit, cached = self._cache.get(key)
        if hit:
            return cached
        data = self._get(
            "/reverse",
            {
                "lat": latitude,
                "lon": longitude,
                "format": "jsonv2",
                "addressdetails": 1,
                "zoom": 18,
            },
        )
        result = None
        if isinstance(data, dict) and "error" not in data and data.get("display_name"):
            result = ReverseResult(data["display_name"], data.get("address", {}))
        self._cache.put(key, result)
        return result
