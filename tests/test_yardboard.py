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
    build_yard_board,
    classify_free_time_lane,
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
