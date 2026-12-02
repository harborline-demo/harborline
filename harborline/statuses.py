"""Canonical shipment status mapping for carrier webhook payloads.

FedEx, UPS, and DHL each emit their own status strings. Tracking pages and
customer notifications need a single Harborline vocabulary so downstream
systems do not fork on carrier-specific wording.
"""

from __future__ import annotations

from typing import Final

# Harborline-wide status vocabulary used by tracking pages and notifications.
CANONICAL_STATUSES: Final[frozenset[str]] = frozenset(
    {
        "label_created",
        "in_transit",
        "out_for_delivery",
        "delivered",
        "exception",
        "returned",
        "unknown",
    }
)

# Carrier-provided strings (case-insensitive) -> Harborline status.
_CARRIER_STATUS_ALIASES: dict[str, str] = {
    # FedEx
    "label created": "label_created",
    "shipment information sent to fedex": "label_created",
    "picked up": "in_transit",
    "in transit": "in_transit",
    "arrived at fedex location": "in_transit",
    "on fedex vehicle for delivery": "out_for_delivery",
    "out for delivery": "out_for_delivery",
    "delivered": "delivered",
    "delivery exception": "exception",
    "shipment exception": "exception",
    "returned to shipper": "returned",
    # UPS
    "label created ups": "label_created",
    "origin scan": "in_transit",
    "departure scan": "in_transit",
    "arrival scan": "in_transit",
    "out for delivery today": "out_for_delivery",
    "delivered ups": "delivered",
    "exception ups": "exception",
    "returning to sender": "returned",
    # DHL
    "shipment picked up": "in_transit",
    "processed at dhl location": "in_transit",
    "with delivery courier": "out_for_delivery",
    "delivered dhl": "delivered",
    "clearance delay": "exception",
    "returned to consignor": "returned",
}


def normalize_carrier_status(raw: str | None) -> str:
    """Map a carrier webhook status string to a Harborline canonical status.

    Blank or unrecognized values return ``unknown`` instead of raising so a
    single odd webhook cannot break the tracking page.
    """
    if raw is None:
        return "unknown"
    cleaned = " ".join(str(raw).strip().lower().split())
    if not cleaned:
        return "unknown"
    if cleaned in CANONICAL_STATUSES:
        return cleaned
    return _CARRIER_STATUS_ALIASES.get(cleaned, "unknown")


def is_canonical_status(status: str) -> bool:
    """Return True when ``status`` is already in the Harborline vocabulary."""
    return status in CANONICAL_STATUSES
