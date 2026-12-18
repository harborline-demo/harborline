"""Tests for container terminal dwell time helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from harborline.dwell import (
    ContainerStay,
    dwell_duration,
    dwell_hours,
    exceeds_free_time,
    flag_over_free_time,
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
