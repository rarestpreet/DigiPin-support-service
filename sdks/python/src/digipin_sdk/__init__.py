"""Python client for the DIGIPIN Address Service."""

from digipin_sdk.client import DigipinClient
from digipin_sdk.errors import DigipinConnectionError, DigipinError
from digipin_sdk.models import (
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

__all__ = [
    "AddressResult",
    "Alternative",
    "Area",
    "Bounds",
    "Clarification",
    "Comparison",
    "Coordinates",
    "DigipinClient",
    "DigipinConnectionError",
    "DigipinError",
    "MapLinks",
    "ParsedAddress",
    "ParsedField",
    "ReverseResult",
]
__version__ = "0.1.0"
