"""Callables exercised by ``scripts/exercise.py`` after each merge."""

from __future__ import annotations

from harborline.carriers import carrier_status_url, lookup_carrier
from harborline.statuses import normalize_carrier_status


def exercise_legacy_carrier_lookups() -> None:
    """Reproduce the post-remap lookup path used by tracking pages.

    Production shipments still carry legacy codes (FEDEX_EXPRESS, UPS_GROUND,
    DHL_*). After the CARRIER_REGISTRY remap those must resolve via aliases.
    """
    for code in ("FEDEX_EXPRESS", "UPS_GROUND", "DHL_EXPRESS", "DHL_ECOMMERCE"):
        entry = lookup_carrier(code)
        url = carrier_status_url(code)
        if not url.startswith("https://"):
            raise ValueError(
                f"carrier lookup returned empty endpoint for code {code!r}: "
                f"expected https URL, got {entry.get('endpoint')!r}"
            )


def exercise_canonical_status_mapping() -> None:
    """Drive the webhook status path used by tracking page updates."""
    samples = (
        ("In Transit", "in_transit"),
        ("Out for Delivery", "out_for_delivery"),
        ("Delivered", "delivered"),
        ("Clearance Delay", "exception"),
        ("", "unknown"),
    )
    for raw, expected in samples:
        got = normalize_carrier_status(raw)
        if got != expected:
            raise ValueError(
                f"status mapping mismatch for {raw!r}: expected {expected!r}, got {got!r}"
            )


EXERCISES = [
    exercise_legacy_carrier_lookups,
    exercise_canonical_status_mapping,
]
