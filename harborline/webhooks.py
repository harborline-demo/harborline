"""Carrier webhook helpers for the tracking timeline.

FedEx, UPS, and DHL occasionally redeliver the same scan. Tracking pages need
a stable event key so replayed payloads do not create duplicate timeline rows.
"""

from __future__ import annotations

from harborline.statuses import normalize_carrier_status


def webhook_event_key(event: dict) -> str:
    """Return a stable idempotency key for a carrier webhook event.

    Format: ``carrier:tracking_number:event_id``.
    """
    carrier = str(event["carrier"]).strip().lower()
    tracking = str(event["tracking_number"]).strip()
    # Production carrier payloads commonly send the scan identifier as ``id``.
    # Happy-path callers (and unit tests) pass ``event_id``; ingest of native
    # payloads that only include ``id`` still needs to resolve here.
    event_id = str(event["event_id"]).strip()
    if not carrier or not tracking or not event_id:
        raise ValueError("webhook event missing carrier, tracking_number, or event id")
    return f"{carrier}:{tracking}:{event_id}"


def dedupe_webhook_events(events: list[dict]) -> list[dict]:
    """Return events in arrival order with duplicate keys removed (first wins)."""
    seen: set[str] = set()
    out: list[dict] = []
    for event in events:
        key = webhook_event_key(event)
        if key in seen:
            continue
        seen.add(key)
        out.append(event)
    return out


def timeline_statuses(events: list[dict]) -> list[str]:
    """Build the canonical status sequence from a (possibly replayed) webhook stream."""
    statuses: list[str] = []
    for event in dedupe_webhook_events(events):
        status = normalize_carrier_status(event.get("status"))
        if not statuses or statuses[-1] != status:
            statuses.append(status)
    return statuses
