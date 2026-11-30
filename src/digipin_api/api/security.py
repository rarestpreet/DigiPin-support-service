"""API key authentication and per-key rate limiting.

Keys are never stored. The server holds the SHA-256 of each key plus a name and a limit. A
request carries the key in the X-API-Key header. With no keys configured, authentication is off.
"""

from __future__ import annotations

import hashlib
import hmac
import threading
import time
from collections import deque
from dataclasses import dataclass

from fastapi import Request

from digipin_api.core.errors import DomainError


class MissingApiKey(DomainError):
    code = "MISSING_API_KEY"


class InvalidApiKey(DomainError):
    code = "INVALID_API_KEY"


class RateLimited(DomainError):
    code = "RATE_LIMITED"

    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.retry_after = retry_after


@dataclass(frozen=True)
class ApiKey:
    name: str
    key_hash: str  # lower-case hex SHA-256
    limit_per_minute: int


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def parse_api_keys(spec: str, default_limit: int) -> list[ApiKey]:
    """Parse 'name:sha256[:limit],name2:sha256' into keys. Raises ValueError if malformed."""
    keys = []
    for item in filter(None, (part.strip() for part in spec.split(","))):
        pieces = item.split(":")
        if len(pieces) not in (2, 3) or not pieces[0] or len(pieces[1]) != 64:
            raise ValueError(f"bad API_KEYS entry (expected name:sha256[:limit]): {pieces[0]!r}")
        try:
            int(pieces[1], 16)
            limit = int(pieces[2]) if len(pieces) == 3 else default_limit
        except ValueError as exc:
            raise ValueError(f"bad API_KEYS entry for {pieces[0]!r}") from exc
        keys.append(ApiKey(pieces[0], pieces[1].lower(), limit))
    return keys


class SlidingWindowLimiter:
    """At most `limit` hits per rolling 60 seconds for each name."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, name: str, limit: int) -> tuple[int, int | None]:
        """Record a hit. Returns (remaining, None) or (0, seconds_until_allowed) when over."""
        now = time.monotonic()
        with self._lock:
            window = self._hits.setdefault(name, deque())
            while window and window[0] <= now - 60:
                window.popleft()
            if len(window) >= limit:
                return 0, max(1, int(window[0] + 60 - now) + 1)
            window.append(now)
            return limit - len(window), None


class ApiKeyGuard:
    """FastAPI dependency. Authenticates the caller and enforces its rate limit."""

    def __init__(self, keys: list[ApiKey]) -> None:
        self._keys = keys
        self._limiter = SlidingWindowLimiter()

    @property
    def enabled(self) -> bool:
        return bool(self._keys)

    def __call__(self, request: Request) -> None:
        if not self._keys:
            return
        presented = request.headers.get("x-api-key")
        if not presented:
            raise MissingApiKey("send your API key in the X-API-Key header")
        digest = hash_key(presented)
        match = None
        for key in self._keys:  # check every key so timing does not reveal which one matched
            if hmac.compare_digest(key.key_hash, digest):
                match = key
        if match is None:
            raise InvalidApiKey("the API key is not valid")
        request.state.api_key_name = match.name
        remaining, retry_after = self._limiter.hit(match.name, match.limit_per_minute)
        request.state.rate_limit = (match.limit_per_minute, remaining)
        if retry_after is not None:
            raise RateLimited(
                f"rate limit of {match.limit_per_minute} requests per minute reached", retry_after
            )
