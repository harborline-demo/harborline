"""Tests for carrier webhook -> Harborline canonical status mapping."""

from __future__ import annotations

import pytest

from harborline.statuses import (
    CANONICAL_STATUSES,
    is_canonical_status,
    normalize_carrier_status,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Shipment information sent to FedEx", "label_created"),
        ("In Transit", "in_transit"),
        ("On FedEx vehicle for delivery", "out_for_delivery"),
        ("Delivered", "delivered"),
        ("Delivery exception", "exception"),
        ("Returned to shipper", "returned"),
        ("Origin Scan", "in_transit"),
        ("Out for Delivery Today", "out_for_delivery"),
        ("Returning to Sender", "returned"),
        ("Shipment picked up", "in_transit"),
        ("With delivery courier", "out_for_delivery"),
        ("Clearance Delay", "exception"),
        ("Returned to consignor", "returned"),
        ("delivered", "delivered"),
        ("  OUT FOR DELIVERY  ", "out_for_delivery"),
    ],
)
def test_known_carrier_statuses_map_to_canonical(raw: str, expected: str) -> None:
    assert normalize_carrier_status(raw) == expected
    assert expected in CANONICAL_STATUSES


@pytest.mark.parametrize("raw", [None, "", "   ", "\t"])
def test_blank_statuses_become_unknown(raw: str | None) -> None:
    assert normalize_carrier_status(raw) == "unknown"


def test_unrecognized_status_becomes_unknown() -> None:
    assert normalize_carrier_status("awaiting customs tea break") == "unknown"


def test_already_canonical_passthrough() -> None:
    for status in sorted(CANONICAL_STATUSES):
        assert normalize_carrier_status(status) == status


def test_is_canonical_status() -> None:
    assert is_canonical_status("in_transit")
    assert not is_canonical_status("In Transit")
