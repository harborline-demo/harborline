"""Tests for yard-board free-time lane classification and snapshot rows."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from harborline.demurrage import DemurrageTariff
from harborline.dwell import ContainerStay
from harborline.yardboard import (
    LANE_APPROACHING,
    LANE_INSIDE,
    LANE_OVERDUE,
    YardBoardRow,
    YardLane,
    build_ranked_yard_board,
    build_yard_board,
    classify_free_time_lane,
    sort_yard_board,
)


def _utc(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


FREE = timedelta(hours=48)
WINDOW = timedelta(hours=12)
TARIFF = DemurrageTariff(daily_rate=150.0, currency="USD")


def test_plenty_of_free_time_lands_on_the_inside_lane() -> None:
    stay = ContainerStay("HLCU1234567", _utc(10, 8), _utc(11, 8))  # 24h dwell
    assert classify_free_time_lane(stay, FREE, WINDOW) == LANE_INSIDE


def test_remaining_inside_warning_window_lands_on_approaching() -> None:
    stay = ContainerStay("HLCU7654321", _utc(9, 8), _utc(11, 4))  # 44h dwell, 4h left
    assert classify_free_time_lane(stay, FREE, WINDOW) == LANE_APPROACHING


def test_dwell_past_free_time_lands_on_the_overdue_lane() -> None:
    stay = ContainerStay("HLCU0000001", _utc(8, 8), _utc(11, 8))  # 72h dwell
    assert classify_free_time_lane(stay, FREE, WINDOW) == LANE_OVERDUE


def test_dwell_equal_to_free_time_is_approaching_not_overdue() -> None:
    """Exact expiry still has zero remaining hours and is not yet billable."""
    stay = ContainerStay("HLCU5555555", _utc(8, 8), _utc(10, 8))  # 48h dwell
    assert classify_free_time_lane(stay, FREE, WINDOW) == LANE_APPROACHING
    rows = build_yard_board([stay], FREE, WINDOW, TARIFF)
    assert rows[0].lane == LANE_APPROACHING
    assert rows[0].remaining_free_hours == 0.0
    assert rows[0].demurrage_amount == 0.0


def test_open_stay_at_exact_free_time_expiry_is_approaching() -> None:
    stay = ContainerStay("HLCU5555555", _utc(8, 8))
    as_of = _utc(10, 8)  # exactly 48h dwell
    assert classify_free_time_lane(stay, FREE, WINDOW, as_of=as_of) == LANE_APPROACHING


def test_exact_expiry_stays_approaching_until_dwell_exceeds_free_time() -> None:
    """A stay that has used the full allowance is not overdue until dwell ticks past it."""
    stay = ContainerStay("HLCU5555555", _utc(8, 8))
    expiry = _utc(10, 8)  # exactly 48h dwell
    just_after = expiry + timedelta(minutes=1)
    assert classify_free_time_lane(stay, FREE, WINDOW, as_of=expiry) == LANE_APPROACHING
    assert classify_free_time_lane(stay, FREE, WINDOW, as_of=just_after) == LANE_OVERDUE
    rows = build_yard_board([stay], FREE, WINDOW, TARIFF, as_of=expiry)
    assert rows[0].lane == LANE_APPROACHING
    assert rows[0].remaining_free_hours == 0.0
    assert rows[0].demurrage_amount == 0.0


def test_open_stay_requires_as_of() -> None:
    stay = ContainerStay("HLCU7654321", _utc(8, 8))
    with pytest.raises(ValueError, match="as_of is required"):
        classify_free_time_lane(stay, FREE, WINDOW)
    assert (
        classify_free_time_lane(stay, FREE, WINDOW, as_of=_utc(11, 8))
        == LANE_OVERDUE
    )


def test_negative_free_time_and_warning_window_rejected() -> None:
    stay = ContainerStay("HLCU1234567", _utc(10, 8), _utc(10, 10))
    with pytest.raises(ValueError, match="non-negative"):
        classify_free_time_lane(stay, timedelta(hours=-1), WINDOW)
    with pytest.raises(ValueError, match="non-negative"):
        classify_free_time_lane(stay, FREE, timedelta(hours=-1))
    with pytest.raises(ValueError, match="non-negative"):
        build_yard_board([stay], timedelta(hours=-1), WINDOW, TARIFF)


def test_snapshot_preserves_order_and_fills_row_fields() -> None:
    plenty = ContainerStay("HLCU1234567", _utc(10, 8), _utc(11, 8))  # 24h
    approaching = ContainerStay("HLCU7654321", _utc(9, 8), _utc(11, 4))  # 44h
    overdue = ContainerStay("HLCU0000001", _utc(8, 8), _utc(11, 8))  # 72h

    rows = build_yard_board(
        [plenty, approaching, overdue],
        FREE,
        WINDOW,
        TARIFF,
    )
    assert [row.container_id for row in rows] == [
        "HLCU1234567",
        "HLCU7654321",
        "HLCU0000001",
    ]
    assert [row.lane for row in rows] == [
        LANE_INSIDE,
        LANE_APPROACHING,
        LANE_OVERDUE,
    ]
    assert rows[0].remaining_free_hours == 24.0
    assert rows[0].demurrage_amount == 0.0
    assert rows[1].remaining_free_hours == 4.0
    assert rows[1].demurrage_amount == 0.0
    assert rows[2].remaining_free_hours == 0.0
    assert rows[2].demurrage_amount == 150.0
    assert rows[2].currency == "USD"


def test_open_stay_snapshot_uses_as_of() -> None:
    open_overdue = ContainerStay("HLCU7654321", _utc(8, 8))
    rows = build_yard_board(
        [open_overdue],
        FREE,
        WINDOW,
        TARIFF,
        as_of=_utc(11, 8),
    )
    assert rows[0].lane == LANE_OVERDUE
    assert rows[0].remaining_free_hours == 0.0
    assert rows[0].demurrage_amount == 150.0


def _row(
    container_id: str,
    lane: YardLane,
    remaining: float,
    demurrage: float,
) -> YardBoardRow:
    return YardBoardRow(
        container_id=container_id,
        lane=lane,
        remaining_free_hours=remaining,
        demurrage_amount=demurrage,
        currency="USD",
    )


def test_sort_puts_overdue_ahead_of_approaching_and_inside() -> None:
    inside = _row("HLCU1234567", LANE_INSIDE, 24.0, 0.0)
    approaching = _row("HLCU7654321", LANE_APPROACHING, 4.0, 0.0)
    overdue = _row("HLCU0000001", LANE_OVERDUE, 0.0, 150.0)

    ranked = sort_yard_board([inside, approaching, overdue])
    assert [row.container_id for row in ranked] == [
        "HLCU0000001",
        "HLCU7654321",
        "HLCU1234567",
    ]


def test_overdue_lane_ranks_higher_demurrage_first() -> None:
    cheaper = _row("HLCU0000001", LANE_OVERDUE, 0.0, 150.0)
    costlier = _row("HLCU9999999", LANE_OVERDUE, 0.0, 300.0)

    ranked = sort_yard_board([cheaper, costlier])
    assert [row.container_id for row in ranked] == ["HLCU9999999", "HLCU0000001"]
    assert [row.demurrage_amount for row in ranked] == [300.0, 150.0]


def test_non_overdue_lanes_rank_least_remaining_free_time_first() -> None:
    plenty = _row("HLCU1234567", LANE_INSIDE, 24.0, 0.0)
    tighter = _row("HLCU2222222", LANE_INSIDE, 13.0, 0.0)
    approaching_later = _row("HLCU7654321", LANE_APPROACHING, 4.0, 0.0)
    approaching_now = _row("HLCU5555555", LANE_APPROACHING, 0.0, 0.0)

    ranked = sort_yard_board(
        [plenty, tighter, approaching_later, approaching_now]
    )
    assert [row.container_id for row in ranked] == [
        "HLCU5555555",
        "HLCU7654321",
        "HLCU2222222",
        "HLCU1234567",
    ]


def test_equal_urgency_breaks_ties_on_container_id() -> None:
    later_id = _row("HLCU7654321", LANE_OVERDUE, 0.0, 150.0)
    earlier_id = _row("HLCU0000001", LANE_OVERDUE, 0.0, 150.0)

    ranked = sort_yard_board([later_id, earlier_id])
    assert [row.container_id for row in ranked] == ["HLCU0000001", "HLCU7654321"]


def test_sort_does_not_mutate_input_or_row_fields() -> None:
    rows = [
        _row("HLCU1234567", LANE_INSIDE, 24.0, 0.0),
        _row("HLCU0000001", LANE_OVERDUE, 0.0, 150.0),
    ]
    original = list(rows)
    ranked = sort_yard_board(rows)
    assert rows == original
    assert ranked[0].lane == LANE_OVERDUE
    assert ranked[0].demurrage_amount == 150.0
    assert ranked[1].remaining_free_hours == 24.0


def test_empty_board_sorts_to_empty() -> None:
    assert sort_yard_board([]) == []


def test_unknown_lane_rejected() -> None:
    row = YardBoardRow(
        container_id="HLCU1234567",
        lane="hold",  # type: ignore[arg-type]
        remaining_free_hours=4.0,
        demurrage_amount=0.0,
        currency="USD",
    )
    with pytest.raises(ValueError, match="unknown yard-board lane"):
        sort_yard_board([row])


def test_ranked_builder_orders_dispatch_without_changing_snapshot_values() -> None:
    plenty = ContainerStay("HLCU1234567", _utc(10, 8), _utc(11, 8))  # 24h inside
    approaching = ContainerStay("HLCU7654321", _utc(9, 8), _utc(11, 4))  # 44h, 4h left
    exact = ContainerStay("HLCU5555555", _utc(8, 8), _utc(10, 8))  # 48h, 0h left
    overdue_one_day = ContainerStay("HLCU0000001", _utc(8, 8))
    overdue_two_days = ContainerStay("HLCU9999999", _utc(7, 8))
    as_of = _utc(11, 8)

    snapshot = build_yard_board(
        [plenty, approaching, exact, overdue_one_day, overdue_two_days],
        FREE,
        WINDOW,
        TARIFF,
        as_of=as_of,
    )
    ranked = build_ranked_yard_board(
        [plenty, approaching, exact, overdue_one_day, overdue_two_days],
        FREE,
        WINDOW,
        TARIFF,
        as_of=as_of,
    )
    assert [row.container_id for row in snapshot] == [
        "HLCU1234567",
        "HLCU7654321",
        "HLCU5555555",
        "HLCU0000001",
        "HLCU9999999",
    ]
    assert [row.container_id for row in ranked] == [
        "HLCU9999999",
        "HLCU0000001",
        "HLCU5555555",
        "HLCU7654321",
        "HLCU1234567",
    ]
    assert {row.container_id: row for row in ranked} == {
        row.container_id: row for row in snapshot
    }
    assert ranked[0].demurrage_amount == 300.0
    assert ranked[1].demurrage_amount == 150.0
    assert ranked[2].lane == LANE_APPROACHING
    assert ranked[2].remaining_free_hours == 0.0
    assert ranked[2].demurrage_amount == 0.0
