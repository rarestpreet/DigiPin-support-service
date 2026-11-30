from __future__ import annotations

from typing import Any, Optional


class DigipinError(Exception):
    """The service answered with an error. `code` is stable, for example INVALID_DIGIPIN."""

    def __init__(
        self,
        code: str,
        message: str,
        status: int,
        trace_id: Optional[str] = None,
        details: Any = None,
        retry_after: Optional[int] = None,
    ) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.status = status
        self.trace_id = trace_id
        self.details = details
        self.retry_after = retry_after  # seconds, set when the code is RATE_LIMITED


class DigipinConnectionError(DigipinError):
    """The service could not be reached."""

    def __init__(self, message: str) -> None:
        super().__init__("CONNECTION_ERROR", message, status=0)
