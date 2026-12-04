"""Google Maps Geocoding API geocoder (opt-in, needs GOOGLE_MAPS_API_KEY).

Terms to respect (checked against Google's published policy, re-check before production):
results may be cached only briefly (latitude and longitude for up to 30 days, so keep the cache
TTL below that), and Geocoding results are meant to be shown on a Google map, not on Leaflet or
OpenStreetMap tiles. The demo page uses Leaflet, so use this provider for API calls, not for the
demo map, unless the terms are cleared. Set a daily quota cap in the Google Cloud console.
"""

from __future__ import annotations

import httpx

from lockin_api.core.address.reference import norm
from lockin_api.core.errors import GeocoderRateLimited, GeocoderUnavailable
from lockin_api.providers.base import GeoBox, GeocodeCandidate, ReverseResult
from lockin_api.providers.cache import TTLCache

URL = "https://maps.googleapis.com/maps/api/geocode/json"
MAX_CACHE_TTL = 30 * 86400.0

# Google has no importance score, so it is derived from how exact the match is.
_LOCATION_TYPE_SCORE = {
    "ROOFTOP": 1.0,
    "RANGE_INTERPOLATED": 0.8,
    "GEOMETRIC_CENTER": 0.5,
    "APPROXIMATE": 0.3,
}
# Google address component type -> the Nominatim-style key the rest of the service expects.
_COMPONENT_KEYS = (
    ("street_number", "house_number"),
    ("route", "road"),
    ("sublocality_level_1", "suburb"),
    ("sublocality", "suburb"),
    ("neighborhood", "neighbourhood"),
    ("locality", "city"),
    ("administrative_area_level_3", "county"),
    ("administrative_area_level_2", "state_district"),
    ("administrative_area_level_1", "state"),
    ("postal_code", "postcode"),
    ("country", "country"),
)


def _components(raw: list[dict]) -> dict[str, str]:
    out: dict[str, str] = {}
    for google_type, key in _COMPONENT_KEYS:
        for comp in raw:
            if google_type in comp.get("types", []) and key not in out:
                out[key] = comp.get("long_name", "")
    return out


class GoogleGeocoder:
    def __init__(
        self,
        api_key: str,
        timeout: float = 10.0,
        cache_size: int = 2048,
        cache_ttl: float = 86400.0,
        client: httpx.Client | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("a Google Maps API key is required")
        self._key = api_key
        self._client = client or httpx.Client(timeout=timeout)
        self._cache = TTLCache(cache_size, min(cache_ttl, MAX_CACHE_TTL))

    def _get(self, params: dict[str, str]) -> list[dict]:
        try:
            response = self._client.get(URL, params={**params, "key": self._key, "language": "en"})
        except httpx.HTTPError:
            raise GeocoderUnavailable("the geocoder could not be reached") from None
        if response.status_code == 429:
            raise GeocoderRateLimited("the geocoder is rate limiting requests, retry shortly")
        if response.status_code != 200:
            raise GeocoderUnavailable(f"the geocoder answered with status {response.status_code}")
        try:
            data = response.json()
        except ValueError as exc:
            raise GeocoderUnavailable("the geocoder returned an unreadable answer") from exc
        status = data.get("status")
        if status in ("OK", "ZERO_RESULTS"):
            return data.get("results", [])
        if status == "OVER_QUERY_LIMIT":
            raise GeocoderRateLimited("the geocoder quota is used up, retry later")
        # REQUEST_DENIED etc: never echo Google's message, it may name the key
        raise GeocoderUnavailable(f"the geocoder answered with status {status}")

    def geocode(self, query: str, bounds: GeoBox | None = None) -> list[GeocodeCandidate]:
        key = ("search", norm(query), bounds)
        hit, cached = self._cache.get(key)
        if hit:
            return cached
        params = {"address": query, "region": "in", "components": "country:IN"}
        if bounds:  # a bias only: Google may still answer outside, the caller checks again
            params["bounds"] = (
                f"{bounds.min_lat},{bounds.min_lon}|{bounds.max_lat},{bounds.max_lon}"
            )
        results = self._get(params)
        candidates = []
        for item in results[:5]:
            loc = item["geometry"]["location"]
            score = _LOCATION_TYPE_SCORE.get(item["geometry"].get("location_type"), 0.3)
            if item.get("partial_match"):
                score *= 0.8
            candidates.append(
                GeocodeCandidate(
                    latitude=float(loc["lat"]),
                    longitude=float(loc["lng"]),
                    display_name=item.get("formatted_address", ""),
                    importance=score,
                    components=_components(item.get("address_components", [])),
                )
            )
        self._cache.put(key, candidates)
        return candidates

    def reverse(self, latitude: float, longitude: float) -> ReverseResult | None:
        key = ("reverse", round(latitude, 5), round(longitude, 5))
        hit, cached = self._cache.get(key)
        if hit:
            return cached
        results = self._get({"latlng": f"{latitude},{longitude}"})
        result = None
        if results:
            best = results[0]
            result = ReverseResult(
                best.get("formatted_address", ""), _components(best.get("address_components", []))
            )
        self._cache.put(key, result)
        return result
