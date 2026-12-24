"""Tests for container terminal dwell time helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from harborline.dwell import (
    ContainerStay,
    approaching_free_time_expiry,
    billable_dwell,
    billable_hours,
    dwell_duration,
    dwell_hours,
    exceeds_free_time,
    flag_approaching_free_time_expiry,
    flag_over_free_time,
    remaining_free_hours,
    remaining_free_time,
)


def _utc(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


def test_closed_stay_dwell_is_gate_out_minus_gate_in() -> None:
    stay = ContainerStay("CONT-1", _utc(10, 8), _utc(10, 14))
    assert dwell_duration(stay) == timedelta(hours=6)
    assert dwell_hours(stay) == 6.0


def test_open_stay_requires_as_of_and_measures_to_that_instant() -> None:
    stay = ContainerStay("CONT-2", _utc(10, 8))
    with pytest.raises(ValueError, match="as_of is required"):
        dwell_duration(stay)
    assert dwell_duration(stay, as_of=_utc(10, 11, 30)) == timedelta(hours=3, minutes=30)
    assert dwell_hours(stay, as_of=_utc(10, 11, 30)) == 3.5


def test_inverted_gate_out_rejected() -> None:
    with pytest.raises(ValueError, match="must not be before"):
        ContainerStay("CONT-3", _utc(10, 14), _utc(10, 8))


def test_mixed_timezone_awareness_rejected() -> None:
    naive_in = datetime(2026, 12, 10, 8, 0)
    aware_out = _utc(10, 14)
    with pytest.raises(ValueError, match="timezone-aware"):
        ContainerStay("CONT-4", naive_in, aware_out)

    stay = ContainerStay("CONT-5", _utc(10, 8))
    with pytest.raises(ValueError, match="timezone-aware"):
        dwell_duration(stay, as_of=datetime(2026, 12, 10, 12, 0))


def test_as_of_before_gate_in_rejected() -> None:
    stay = ContainerStay("CONT-6", _utc(10, 12))
    with pytest.raises(ValueError, match="must not be before"):
        dwell_duration(stay, as_of=_utc(10, 8))


def test_exceeds_free_time_and_flagging() -> None:
    free = timedelta(hours=48)
    under = ContainerStay("CONT-7", _utc(10, 8), _utc(11, 8))  # 24h
    over = ContainerStay("CONT-8", _utc(8, 8), _utc(11, 8))  # 72h
    open_over = ContainerStay("CONT-9", _utc(8, 8))

    assert not exceeds_free_time(under, free)
    assert exceeds_free_time(over, free)
    assert exceeds_free_time(open_over, free, as_of=_utc(11, 8))

    flagged = flag_over_free_time(
        [under, over, open_over],
        free,
        as_of=_utc(11, 8),
    )
    assert [s.container_id for s in flagged] == ["CONT-8", "CONT-9"]


def test_negative_free_time_rejected() -> None:
    stay = ContainerStay("CONT-10", _utc(10, 8), _utc(10, 10))
    with pytest.raises(ValueError, match="non-negative"):
        exceeds_free_time(stay, timedelta(hours=-1))
    with pytest.raises(ValueError, match="non-negative"):
        remaining_free_time(stay, timedelta(hours=-1))
    with pytest.raises(ValueError, match="non-negative"):
        billable_dwell(stay, timedelta(hours=-1))


def test_remaining_free_time_counts_down_until_allowance_is_gone() -> None:
    free = timedelta(hours=48)
    under = ContainerStay("CONT-11", _utc(10, 8), _utc(11, 8))  # 24h
    exact = ContainerStay("CONT-12", _utc(8, 8), _utc(10, 8))  # 48h
    over = ContainerStay("CONT-13", _utc(8, 8), _utc(11, 8))  # 72h

    assert remaining_free_time(under, free) == timedelta(hours=24)
    assert remaining_free_hours(under, free) == 24.0
    assert remaining_free_time(exact, free) == timedelta(0)
    assert remaining_free_time(over, free) == timedelta(0)
    assert not exceeds_free_time(exact, free)


def test_billable_dwell_starts_only_after_free_time() -> None:
    free = timedelta(hours=48)
    under = ContainerStay("CONT-14", _utc(10, 8), _utc(11, 8))  # 24h
    exact = ContainerStay("CONT-15", _utc(8, 8), _utc(10, 8))  # 48h
    over = ContainerStay("CONT-16", _utc(8, 8), _utc(11, 8))  # 72h

    assert billable_dwell(under, free) == timedelta(0)
    assert billable_dwell(exact, free) == timedelta(0)
    assert billable_dwell(over, free) == timedelta(hours=24)
    assert billable_hours(over, free) == 24.0


def test_open_stay_remaining_and_billable_require_as_of() -> None:
    free = timedelta(hours=48)
    stay = ContainerStay("CONT-17", _utc(8, 8))

    with pytest.raises(ValueError, match="as_of is required"):
        remaining_free_time(stay, free)
    with pytest.raises(ValueError, match="as_of is required"):
        billable_dwell(stay, free)

    assert remaining_free_hours(stay, free, as_of=_utc(9, 8)) == 24.0
    assert billable_hours(stay, free, as_of=_utc(11, 8)) == 24.0


def test_approaching_when_remaining_free_time_is_inside_warning_window() -> None:
    free = timedelta(hours=48)
    window = timedelta(hours=12)
    plenty = ContainerStay("CONT-18", _utc(10, 8), _utc(11, 8))  # 24h dwell, 24h left
    approaching = ContainerStay("CONT-19", _utc(9, 8), _utc(11, 4))  # 44h dwell, 4h left
    exact_window = ContainerStay("CONT-20", _utc(9, 8), _utc(10, 20))  # 36h dwell, 12h left

    assert not approaching_free_time_expiry(plenty, free, window)
    assert approaching_free_time_expiry(approaching, free, window)
    assert approaching_free_time_expiry(exact_window, free, window)


def test_free_time_equality_is_approaching_but_not_yet_over() -> None:
    free = timedelta(hours=48)
    window = timedelta(hours=12)
    exact = ContainerStay("CONT-21", _utc(8, 8), _utc(10, 8))  # 48h dwell

    assert remaining_free_time(exact, free) == timedelta(0)
    assert not exceeds_free_time(exact, free)
    assert approaching_free_time_expiry(exact, free, window)


def test_already_past_free_time_is_not_on_the_approaching_list() -> None:
    free = timedelta(hours=48)
    window = timedelta(hours=12)
    over = ContainerStay("CONT-22", _utc(8, 8), _utc(11, 8))  # 72h dwell

    assert exceeds_free_time(over, free)
    assert not approaching_free_time_expiry(over, free, window)


def test_flag_approaching_preserves_order_and_skips_overdue() -> None:
    free = timedelta(hours=48)
    window = timedelta(hours=12)
    plenty = ContainerStay("CONT-23", _utc(10, 8), _utc(11, 8))
    approaching = ContainerStay("CONT-24", _utc(9, 8), _utc(11, 4))
    overdue = ContainerStay("CONT-25", _utc(8, 8))
    open_approaching = ContainerStay("CONT-26", _utc(9, 10))

    flagged = flag_approaching_free_time_expiry(
        [plenty, approaching, overdue, open_approaching],
        free,
        window,
        as_of=_utc(11, 8),
    )
    assert [stay.container_id for stay in flagged] == ["CONT-24", "CONT-26"]


def test_negative_warning_window_rejected() -> None:
    stay = ContainerStay("CONT-27", _utc(10, 8), _utc(10, 10))
    with pytest.raises(ValueError, match="non-negative"):
        approaching_free_time_expiry(stay, timedelta(hours=48), timedelta(hours=-1))
    with pytest.raises(ValueError, match="non-negative"):
        flag_approaching_free_time_expiry(
            [stay], timedelta(hours=48), timedelta(hours=-1)
        )
