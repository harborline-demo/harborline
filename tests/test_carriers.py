"""Tests for canonical carrier registry lookups."""

from __future__ import annotations

import pytest

from harborline.carriers import (
    CARRIER_REGISTRY,
    carrier_status_url,
    lookup_carrier,
    normalize_carrier_code,
)


@pytest.mark.parametrize(
    "key",
    ["fedex_express", "ups_ground", "dhl_express", "dhl_ecommerce"],
)
def test_canonical_keys_resolve(key: str) -> None:
    assert normalize_carrier_code(key) == key
    entry = lookup_carrier(key)
    assert entry["endpoint"].startswith("https://")
    assert carrier_status_url(key) == entry["endpoint"]


def test_new_style_keys_still_resolve() -> None:
    assert normalize_carrier_code("fedex_express") == "fedex_express"
    assert lookup_carrier("ups_ground")["name"] == "UPS Ground"


def test_unknown_code_raises_keyerror() -> None:
    with pytest.raises(KeyError, match="CARRIER_REGISTRY"):
        normalize_carrier_code("UNKNOWN_CARRIER")


def test_empty_code_raises_valueerror() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        normalize_carrier_code("")


def test_registry_entries_have_https_endpoints() -> None:
    for key, entry in CARRIER_REGISTRY.items():
        assert lookup_carrier(key) is entry
        assert str(entry["endpoint"]).startswith("https://")


def test_lookup_rejects_missing_https_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        CARRIER_REGISTRY,
        "fedex_express",
        {"name": "FedEx Express", "endpoint": None},
    )
    with pytest.raises(ValueError, match="empty endpoint"):
        lookup_carrier("fedex_express")
