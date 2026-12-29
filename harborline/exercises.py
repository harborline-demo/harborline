"""Callables exercised by ``scripts/exercise.py`` after each merge."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from harborline.berths import (
    BerthWindow,
    assign_berth,
    check_berth_assignment,
    reconcile_overdue_windows,
)
from harborline.carriers import carrier_status_url, lookup_carrier
from harborline.demurrage import DemurrageTariff, billable_days, estimate_demurrage
from harborline.dwell import (
    ContainerStay,
    billable_hours,
    dwell_hours,
    flag_approaching_free_time_expiry,
    flag_over_free_time,
    remaining_free_hours,
)
from harborline.statuses import normalize_carrier_status
from harborline.webhooks import dedupe_webhook_events, timeline_statuses
from harborline.yardboard import build_ranked_yard_board, build_yard_board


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


def exercise_webhook_event_dedupe() -> None:
    """Drive the production webhook ingest path used by the tracking timeline.

    Carriers redeliver scan events using their native ``id`` field. Deduping
    must collapse replays without failing on payload shape.
    """
    events = [
        {
            "carrier": "fedex_express",
            "tracking_number": "794612345678",
            "id": "scan-001",
            "status": "In Transit",
        },
        {
            "carrier": "fedex_express",
            "tracking_number": "794612345678",
            "id": "scan-001",
            "status": "In Transit",
        },
        {
            "carrier": "fedex_express",
            "tracking_number": "794612345678",
            "id": "scan-002",
            "status": "Out for Delivery",
        },
    ]
    deduped = dedupe_webhook_events(events)
    if len(deduped) != 2:
        raise ValueError(f"expected 2 unique events after dedupe, got {len(deduped)}")
    statuses = timeline_statuses(events)
    if statuses != ["in_transit", "out_for_delivery"]:
        raise ValueError(f"unexpected timeline statuses: {statuses!r}")


def exercise_berth_window_assignment() -> None:
    """Drive the berth scheduler with a standard back-to-back vessel turnaround."""
    morning = BerthWindow(
        berth_id="BERTH-4",
        vessel_id="MV-PACIFIC",
        start=datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc),
        end=datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc),
    )
    afternoon = BerthWindow(
        berth_id="BERTH-4",
        vessel_id="MV-HORIZON",
        start=datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc),
        end=datetime(2026, 12, 9, 16, 0, tzinfo=timezone.utc),
    )
    schedule = assign_berth([morning], afternoon)
    if len(schedule) != 2:
        raise ValueError(f"expected 2 scheduled berth windows, got {len(schedule)}")

    overlapping = BerthWindow(
        berth_id="BERTH-4",
        vessel_id="MV-CORAL",
        start=datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc),
        end=datetime(2026, 12, 9, 13, 0, tzinfo=timezone.utc),
    )
    preflight = check_berth_assignment(schedule, overlapping)
    if preflight.allowed or len(preflight.conflicts) != 2:
        raise ValueError(
            f"expected preflight overlap rejection with 2 conflicts, got {preflight!r}"
        )


def exercise_overdue_berth_reconciliation() -> None:
    """Release a berth whose previous window slipped past its due time."""
    stale = BerthWindow(
        berth_id="BERTH-4",
        vessel_id="MV-PACIFIC",
        start=datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc),
        end=datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc),
    )
    now = datetime(2026, 12, 9, 13, 0, tzinfo=timezone.utc)
    remaining = reconcile_overdue_windows([stale], now)
    if remaining:
        raise ValueError(f"expected overdue window to be reconciled away, got {remaining!r}")

    arrival = BerthWindow(
        berth_id="BERTH-4",
        vessel_id="MV-HORIZON",
        start=datetime(2026, 12, 9, 12, 15, tzinfo=timezone.utc),
        end=datetime(2026, 12, 9, 16, 0, tzinfo=timezone.utc),
    )
    schedule = assign_berth([stale], arrival, now=now)
    if schedule != [arrival]:
        raise ValueError(f"expected reassignment after reconcile, got {schedule!r}")


def exercise_container_dwell_time() -> None:
    """Drive the yard-board dwell path used to highlight demurrage risk."""
    closed = ContainerStay(
        container_id="HLCU1234567",
        gate_in=datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc),
        gate_out=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
    )
    if dwell_hours(closed) != 48.0:
        raise ValueError(f"expected 48h closed dwell, got {dwell_hours(closed)!r}")

    open_stay = ContainerStay(
        container_id="HLCU7654321",
        gate_in=datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc),
    )
    as_of = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)
    free_time = timedelta(hours=48)
    flagged = flag_over_free_time([closed, open_stay], free_time, as_of=as_of)
    if [stay.container_id for stay in flagged] != ["HLCU7654321"]:
        raise ValueError(f"unexpected over-free-time containers: {flagged!r}")


def exercise_remaining_free_time_and_billable_dwell() -> None:
    """Drive the yard-board path that shows remaining free time and billed hours."""
    free_time = timedelta(hours=48)
    still_free = ContainerStay(
        container_id="HLCU1234567",
        gate_in=datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc),
        gate_out=datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc),
    )
    if remaining_free_hours(still_free, free_time) != 24.0:
        raise ValueError(
            f"expected 24h remaining free time, got {remaining_free_hours(still_free, free_time)!r}"
        )
    if billable_hours(still_free, free_time) != 0.0:
        raise ValueError(
            f"expected no billable hours inside free time, got {billable_hours(still_free, free_time)!r}"
        )

    overdue = ContainerStay(
        container_id="HLCU7654321",
        gate_in=datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc),
    )
    as_of = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)
    if remaining_free_hours(overdue, free_time, as_of=as_of) != 0.0:
        raise ValueError(
            f"expected remaining free time to be exhausted, got "
            f"{remaining_free_hours(overdue, free_time, as_of=as_of)!r}"
        )
    if billable_hours(overdue, free_time, as_of=as_of) != 24.0:
        raise ValueError(
            f"expected 24h billable dwell, got {billable_hours(overdue, free_time, as_of=as_of)!r}"
        )


def exercise_demurrage_estimate() -> None:
    """Drive the yard-board path that estimates demurrage from billed dwell.

    Terminals bill a started 24-hour period once free time is gone. A
    container that is only a few hours past free time still accrues one
    day's rate on the board.
    """
    free_time = timedelta(hours=48)
    tariff = DemurrageTariff(daily_rate=150.0, currency="USD")

    still_free = ContainerStay(
        container_id="HLCU1234567",
        gate_in=datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc),
        gate_out=datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc),
    )
    inside = estimate_demurrage(still_free, free_time, tariff)
    if inside.amount != 0.0 or inside.billable_days != 0:
        raise ValueError(f"expected no demurrage inside free time, got {inside!r}")

    started_day = ContainerStay(
        container_id="HLCU7654321",
        gate_in=datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc),
    )
    as_of = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    days = billable_days(started_day, free_time, as_of=as_of)
    if days != 1:
        raise ValueError(
            f"expected 1 started billable day after free time, got {days!r}"
        )
    estimate = estimate_demurrage(started_day, free_time, tariff, as_of=as_of)
    if estimate.amount != 150.0 or estimate.currency != "USD":
        raise ValueError(
            f"expected $150.00 USD demurrage for a started billable day, got {estimate!r}"
        )


def exercise_approaching_free_time_expiry() -> None:
    """Drive the yard-board path that warns before free time is exhausted."""
    free_time = timedelta(hours=48)
    warning_window = timedelta(hours=12)

    plenty = ContainerStay(
        container_id="HLCU1234567",
        gate_in=datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc),
        gate_out=datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc),
    )
    approaching = ContainerStay(
        container_id="HLCU7654321",
        gate_in=datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc),
        gate_out=datetime(2026, 12, 11, 4, 0, tzinfo=timezone.utc),
    )
    overdue = ContainerStay(
        container_id="HLCU0000001",
        gate_in=datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc),
    )
    as_of = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)
    flagged = flag_approaching_free_time_expiry(
        [plenty, approaching, overdue],
        free_time,
        warning_window,
        as_of=as_of,
    )
    if [stay.container_id for stay in flagged] != ["HLCU7654321"]:
        raise ValueError(f"unexpected approaching free-time containers: {flagged!r}")


def exercise_yard_board_free_time_lanes() -> None:
    """Drive the yard-board snapshot used to sort containers into free-time lanes.

    A stay whose dwell equals the free-time allowance has zero remaining hours
    and is not yet billable, so the board should keep it on the approaching
    lane rather than treating it as overdue.
    """
    free_time = timedelta(hours=48)
    warning_window = timedelta(hours=12)
    tariff = DemurrageTariff(daily_rate=150.0, currency="USD")

    plenty = ContainerStay(
        container_id="HLCU1234567",
        gate_in=datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc),
        gate_out=datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc),
    )
    approaching = ContainerStay(
        container_id="HLCU7654321",
        gate_in=datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc),
        gate_out=datetime(2026, 12, 11, 4, 0, tzinfo=timezone.utc),
    )
    exact = ContainerStay(
        container_id="HLCU5555555",
        gate_in=datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc),
        gate_out=datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc),
    )
    overdue = ContainerStay(
        container_id="HLCU0000001",
        gate_in=datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc),
    )
    as_of = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)
    rows = build_yard_board(
        [plenty, approaching, exact, overdue],
        free_time,
        warning_window,
        tariff,
        as_of=as_of,
    )
    expected = {
        "HLCU1234567": "inside",
        "HLCU7654321": "approaching",
        "HLCU5555555": "approaching",
        "HLCU0000001": "overdue",
    }
    got = {row.container_id: row.lane for row in rows}
    if got != expected:
        raise ValueError(f"yard board lane mismatch: expected {expected!r}, got {got!r}")
    exact_row = next(row for row in rows if row.container_id == "HLCU5555555")
    if exact_row.remaining_free_hours != 0.0 or exact_row.demurrage_amount != 0.0:
        raise ValueError(
            f"expected exact free-time stay to show 0h remaining and $0 demurrage, "
            f"got {exact_row!r}"
        )


def exercise_ranked_yard_board() -> None:
    """Drive the dispatch ranking used when the morning yard board is posted.

    Overdue stays with the highest demurrage come first, then approaching
    stays with the least remaining free time, then stays still inside the
    allowance. Ranking must not change lane assignment or billed amounts.
    """
    free_time = timedelta(hours=48)
    warning_window = timedelta(hours=12)
    tariff = DemurrageTariff(daily_rate=150.0, currency="USD")

    plenty = ContainerStay(
        container_id="HLCU1234567",
        gate_in=datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc),
        gate_out=datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc),
    )
    approaching = ContainerStay(
        container_id="HLCU7654321",
        gate_in=datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc),
        gate_out=datetime(2026, 12, 11, 4, 0, tzinfo=timezone.utc),
    )
    exact = ContainerStay(
        container_id="HLCU5555555",
        gate_in=datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc),
        gate_out=datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc),
    )
    overdue_one_day = ContainerStay(
        container_id="HLCU0000001",
        gate_in=datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc),
    )
    overdue_two_days = ContainerStay(
        container_id="HLCU9999999",
        gate_in=datetime(2026, 12, 7, 8, 0, tzinfo=timezone.utc),
    )
    as_of = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)
    stays = [plenty, approaching, exact, overdue_one_day, overdue_two_days]
    ranked = build_ranked_yard_board(
        stays,
        free_time,
        warning_window,
        tariff,
        as_of=as_of,
    )
    expected_ids = [
        "HLCU9999999",
        "HLCU0000001",
        "HLCU5555555",
        "HLCU7654321",
        "HLCU1234567",
    ]
    got_ids = [row.container_id for row in ranked]
    if got_ids != expected_ids:
        raise ValueError(
            f"ranked yard board order mismatch: expected {expected_ids!r}, got {got_ids!r}"
        )
    if ranked[0].demurrage_amount != 300.0 or ranked[1].demurrage_amount != 150.0:
        raise ValueError(
            f"expected overdue demurrage 300 then 150, got "
            f"{[row.demurrage_amount for row in ranked[:2]]!r}"
        )
    snapshot = build_yard_board(
        stays, free_time, warning_window, tariff, as_of=as_of
    )
    if {row.container_id: row for row in ranked} != {
        row.container_id: row for row in snapshot
    }:
        raise ValueError("ranking changed yard-board row values")


EXERCISES = [
    exercise_legacy_carrier_lookups,
    exercise_canonical_status_mapping,
    exercise_webhook_event_dedupe,
    exercise_berth_window_assignment,
    exercise_overdue_berth_reconciliation,
    exercise_container_dwell_time,
    exercise_remaining_free_time_and_billable_dwell,
    exercise_demurrage_estimate,
    exercise_approaching_free_time_expiry,
    exercise_yard_board_free_time_lanes,
    exercise_ranked_yard_board,
]
