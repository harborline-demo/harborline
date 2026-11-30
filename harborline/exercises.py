"""Callables exercised by ``scripts/exercise.py`` after each merge."""

from __future__ import annotations

from harborline.carriers import carrier_status_url, lookup_carrier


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


EXERCISES = [
    exercise_legacy_carrier_lookups,
]
