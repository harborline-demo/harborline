"""Tests for carrier webhook event dedupe and timeline status helpers."""

from __future__ import annotations

import pytest

from harborline.webhooks import (
    dedupe_webhook_events,
    timeline_statuses,
    webhook_event_key,
)


def _event(
    *,
    carrier: str = "fedex_express",
    tracking_number: str = "794612345678",
    event_id: str = "scan-1",
    status: str = "In Transit",
) -> dict:
    return {
        "carrier": carrier,
        "tracking_number": tracking_number,
        "event_id": event_id,
        "status": status,
    }


def test_webhook_event_key_is_stable() -> None:
    event = _event()
    assert webhook_event_key(event) == "fedex_express:794612345678:scan-1"
    assert webhook_event_key(event) == webhook_event_key(dict(event))


def test_dedupe_keeps_first_occurrence_of_replayed_scan() -> None:
    first = _event(event_id="scan-1", status="In Transit")
    replay = _event(event_id="scan-1", status="In Transit")
    next_scan = _event(event_id="scan-2", status="Out for Delivery")
    assert dedupe_webhook_events([first, replay, next_scan]) == [first, next_scan]


def test_timeline_statuses_collapses_replays_and_maps_canonical() -> None:
    events = [
        _event(event_id="a", status="In Transit"),
        _event(event_id="a", status="In Transit"),
        _event(event_id="b", status="Out for Delivery"),
        _event(event_id="c", status="Delivered"),
    ]
    assert timeline_statuses(events) == [
        "in_transit",
        "out_for_delivery",
        "delivered",
    ]


def test_timeline_skips_duplicate_adjacent_canonical_status() -> None:
    events = [
        _event(event_id="a", status="Picked Up"),
        _event(event_id="b", status="In Transit"),
    ]
    # Both map to in_transit; timeline should keep a single row.
    assert timeline_statuses(events) == ["in_transit"]


def test_missing_required_fields_raise() -> None:
    with pytest.raises(KeyError):
        webhook_event_key({"carrier": "ups_ground", "tracking_number": "1Z"})


def test_native_carrier_id_field_is_accepted() -> None:
    """Native carrier webhooks send ``id``; dedupe must not KeyError on event_id."""
    native = {
        "carrier": "fedex_express",
        "tracking_number": "794612345678",
        "id": "scan-001",
        "status": "In Transit",
    }
    replay = dict(native)
    follow_up = {
        "carrier": "fedex_express",
        "tracking_number": "794612345678",
        "id": "scan-002",
        "status": "Out for Delivery",
    }
    assert webhook_event_key(native) == "fedex_express:794612345678:scan-001"
    assert dedupe_webhook_events([native, replay, follow_up]) == [native, follow_up]
    assert timeline_statuses([native, replay, follow_up]) == [
        "in_transit",
        "out_for_delivery",
    ]


def test_event_id_preferred_over_native_id() -> None:
    event = {
        "carrier": "ups_ground",
        "tracking_number": "1Z999",
        "event_id": "canonical-1",
        "id": "native-ignored",
        "status": "In Transit",
    }
    assert webhook_event_key(event) == "ups_ground:1Z999:canonical-1"
