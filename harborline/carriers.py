"""Carrier registry lookups for shipment status polling.

After the CARRIER_REGISTRY remap deploy, registry keys use lowercase snake_case
(e.g. ``fedex_express``). Shipments in the DB still store legacy codes
(``FEDEX_EXPRESS``, ``UPS_GROUND``, ``DHL_*``). Lookups must resolve those
legacy codes through an alias map before hitting the registry.
"""

from __future__ import annotations

from typing import Any

# New-style registry keys introduced by the remap deploy.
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

# Legacy shipment codes still stored in the DB after the remap.
LEGACY_CARRIER_ALIASES: dict[str, str] = {
    "FEDEX_EXPRESS": "fedex_express",
    "FEDEX_GROUND": "fedex_ground",
    "UPS_GROUND": "ups_ground",
    "UPS_NEXT_DAY": "ups_next_day",
    "DHL_EXPRESS": "dhl_express",
    "DHL_ECOMMERCE": "dhl_ecommerce",
}


def normalize_carrier_code(code: str) -> str:
    """Map a shipment carrier code to the current registry key.

    Accepts both legacy uppercase codes and already-remapped keys.
    """
    if not code:
        raise ValueError("carrier code must be a non-empty string")
    if code in CARRIER_REGISTRY:
        return code
    alias = LEGACY_CARRIER_ALIASES.get(code)
    if alias is not None:
        return alias
    # Soft normalize: FEDEX_EXPRESS-style -> fedex_express
    soft = code.strip().lower()
    if soft in CARRIER_REGISTRY:
        return soft
    raise KeyError(
        f"{code!r} not found in CARRIER_REGISTRY after deploy; "
        f"legacy code {code!r} no longer resolves"
    )


def lookup_carrier(code: str) -> dict[str, Any]:
    """Return the registry entry for ``code``, resolving legacy aliases."""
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
    """Return the HTTPS status endpoint for a carrier code (legacy-safe)."""
    return str(lookup_carrier(code)["endpoint"])
