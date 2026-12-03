"""Carrier registry lookups for shipment status polling.

Registry keys are lowercase snake_case (e.g. ``fedex_express``). Call sites
should pass canonical keys; lookup is a straight registry read.
"""

from __future__ import annotations

from typing import Any

# Canonical registry keys (lowercase snake_case).
CARRIER_REGISTRY: dict[str, dict[str, Any]] = {
    "fedex_express": {
        "name": "FedEx Express",
        "endpoint": "https://carriers.harborline.example/fedex/express/status",
    },
    "fedex_ground": {
        "name": "FedEx Ground",
        "endpoint": "https://carriers.harborline.example/fedex/ground/status",
    },
    "ups_ground": {
        "name": "UPS Ground",
        "endpoint": "https://carriers.harborline.example/ups/ground/status",
    },
    "ups_next_day": {
        "name": "UPS Next Day Air",
        "endpoint": "https://carriers.harborline.example/ups/next-day/status",
    },
    "dhl_express": {
        "name": "DHL Express",
        "endpoint": "https://carriers.harborline.example/dhl/express/status",
    },
    "dhl_ecommerce": {
        "name": "DHL eCommerce",
        "endpoint": "https://carriers.harborline.example/dhl/ecommerce/status",
    },
}


def normalize_carrier_code(code: str) -> str:
    """Return ``code`` when it is a known registry key."""
    if not code:
        raise ValueError("carrier code must be a non-empty string")
    if code in CARRIER_REGISTRY:
        return code
    raise KeyError(f"{code!r} not found in CARRIER_REGISTRY")


def lookup_carrier(code: str) -> dict[str, Any]:
    """Return the registry entry for a canonical carrier code."""
    key = normalize_carrier_code(code)
    entry = CARRIER_REGISTRY[key]
    endpoint = entry.get("endpoint")
    if not endpoint or not str(endpoint).startswith("https://"):
        raise ValueError(
            f"carrier lookup returned empty endpoint for code {code!r}: "
            f"expected https URL, got {endpoint!r}"
        )
    return entry


def carrier_status_url(code: str) -> str:
    """Return the HTTPS status endpoint for a canonical carrier code."""
    return str(lookup_carrier(code)["endpoint"])
