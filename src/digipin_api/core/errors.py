"""Domain errors. Each carries a stable machine-readable code.

HTTP status mapping lives in the api layer, never here.
"""

from __future__ import annotations


class DomainError(Exception):
    code = "INTERNAL_ERROR"

    def __init__(self, message: str, details: object | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class CoordinatesOutOfBounds(DomainError):
    code = "COORDINATES_OUT_OF_BOUNDS"


class InvalidDigipin(DomainError):
    code = "INVALID_DIGIPIN"


class AddressNotFound(DomainError):
    code = "ADDRESS_NOT_FOUND"


class GeocoderUnavailable(DomainError):
    code = "GEOCODER_UNAVAILABLE"


class GeocoderRateLimited(DomainError):
    code = "GEOCODER_RATE_LIMITED"
