"""Tests for berth window overlap detection and vessel assignment."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from harborline.berths import (
    AssignmentCheck,
    BerthConflictError,
    BerthWindow,
    assign_berth,
    check_berth_assignment,
    detect_schedule_overlaps,
    find_conflicting_windows,
    find_overdue_windows,
    reconcile_overdue_windows,
    vessels_conflict,
    window_is_overdue,
    windows_overlap,
)


def _utc(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, 9, hour, minute, tzinfo=timezone.utc)


def test_non_overlapping_windows_with_gap_allowed() -> None:
    morning = BerthWindow("BERTH-1", "MV-ATLAS", _utc(8), _utc(11))
    afternoon = BerthWindow("BERTH-1", "MV-BOREALIS", _utc(13), _utc(16))

    assert not windows_overlap(morning, afternoon)
    schedule = assign_berth([morning], afternoon)
    assert len(schedule) == 2


def test_overlapping_windows_same_berth_raises_conflict() -> None:
    existing = BerthWindow("BERTH-2", "MV-ATLAS", _utc(8), _utc(12))
    candidate = BerthWindow("BERTH-2", "MV-CORAL", _utc(10), _utc(14))

    assert windows_overlap(existing, candidate)
    assert find_conflicting_windows([existing], candidate) == [existing]
    with pytest.raises(BerthConflictError, match="BERTH-2"):
        assign_berth([existing], candidate)


def test_overlapping_times_different_berths_allowed() -> None:
    berth_a = BerthWindow("BERTH-1", "MV-ATLAS", _utc(8), _utc(12))
    berth_b = BerthWindow("BERTH-2", "MV-CORAL", _utc(9), _utc(13))

    assert not windows_overlap(berth_a, berth_b)
    schedule = assign_berth([berth_a], berth_b)
    assert len(schedule) == 2


def test_invalid_window_end_before_or_equal_start_raises() -> None:
    with pytest.raises(ValueError, match="must be after"):
        BerthWindow("BERTH-1", "MV-ATLAS", _utc(12), _utc(12))

    with pytest.raises(ValueError, match="must be after"):
        BerthWindow("BERTH-1", "MV-ATLAS", _utc(14), _utc(12))


def test_back_to_back_windows_sharing_boundary_allowed() -> None:
    """A vessel may occupy a berth until noon and the next vessel may start at noon."""
    first = BerthWindow("BERTH-4", "MV-PACIFIC", _utc(8), _utc(12))
    second = BerthWindow("BERTH-4", "MV-HORIZON", _utc(12), _utc(16))

    assert not windows_overlap(first, second)
    assert not windows_overlap(second, first)
    assert find_conflicting_windows([first], second) == []
    check = check_berth_assignment([first], second)
    assert check.allowed
    schedule = assign_berth([first], second)
    assert schedule == [first, second]


def test_mixed_timezone_awareness_raises_value_error() -> None:
    naive_start = datetime(2026, 12, 9, 8, 0)
    aware_end = _utc(12)

    with pytest.raises(ValueError, match="timezone-aware"):
        BerthWindow("BERTH-1", "MV-ATLAS", naive_start, aware_end)


def test_vessel_double_booking_across_berths_is_rejected() -> None:
    existing = BerthWindow("BERTH-1", "MV-ATLAS", _utc(8), _utc(12))
    candidate = BerthWindow("BERTH-2", "MV-ATLAS", _utc(10), _utc(14))

    assert not windows_overlap(existing, candidate)
    assert vessels_conflict(existing, candidate)
    assert find_conflicting_windows([existing], candidate) == [existing]

    check = check_berth_assignment([existing], candidate)
    assert check == AssignmentCheck(
        allowed=False,
        conflicts=(existing,),
        reason=check.reason,
    )
    assert check.reason is not None and "double-book" in check.reason

    with pytest.raises(BerthConflictError, match="double-book"):
        assign_berth([existing], candidate)


def test_min_turnaround_buffer_enforced_when_configured() -> None:
    first = BerthWindow("BERTH-3", "MV-ATLAS", _utc(8), _utc(12))
    tight_next = BerthWindow("BERTH-3", "MV-BOREALIS", _utc(12, 15), _utc(15))
    spaced_next = BerthWindow("BERTH-3", "MV-BOREALIS", _utc(12, 30), _utc(15))

    buffer = timedelta(minutes=30)
    assert windows_overlap(first, tight_next, min_turnaround=buffer)
    assert not windows_overlap(first, spaced_next, min_turnaround=buffer)

    check = check_berth_assignment([first], tight_next, min_turnaround=buffer)
    assert not check.allowed
    assert check.conflicts == (first,)

    schedule = assign_berth([first], spaced_next, min_turnaround=buffer)
    assert schedule == [first, spaced_next]


def test_negative_min_turnaround_raises_value_error() -> None:
    first = BerthWindow("BERTH-3", "MV-ATLAS", _utc(8), _utc(12))
    second = BerthWindow("BERTH-3", "MV-BOREALIS", _utc(12), _utc(15))

    with pytest.raises(ValueError, match="non-negative"):
        windows_overlap(first, second, min_turnaround=timedelta(minutes=-5))


def test_detect_schedule_overlaps_reports_berth_and_vessel_conflicts() -> None:
    w1 = BerthWindow("BERTH-1", "MV-ATLAS", _utc(8), _utc(12))
    w2 = BerthWindow("BERTH-1", "MV-CORAL", _utc(11), _utc(14))
    w3 = BerthWindow("BERTH-2", "MV-ATLAS", _utc(10), _utc(13))
    w4 = BerthWindow("BERTH-3", "MV-HORIZON", _utc(14), _utc(18))

    overlaps = detect_schedule_overlaps([w1, w2, w3, w4])
    assert overlaps == [(w1, w2), (w1, w3)]


def test_window_is_overdue_at_scheduled_end() -> None:
    window = BerthWindow("BERTH-4", "MV-PACIFIC", _utc(8), _utc(12))

    assert not window_is_overdue(window, _utc(11, 59))
    assert window_is_overdue(window, _utc(12))
    assert window_is_overdue(window, _utc(13))


def test_reconcile_drops_windows_that_slipped_past_due() -> None:
    overdue = BerthWindow("BERTH-4", "MV-PACIFIC", _utc(8), _utc(12))
    still_open = BerthWindow("BERTH-5", "MV-HORIZON", _utc(11), _utc(16))
    upcoming = BerthWindow("BERTH-6", "MV-CORAL", _utc(14), _utc(18))
    now = _utc(13)

    assert find_overdue_windows([overdue, still_open, upcoming], now) == [overdue]
    assert reconcile_overdue_windows([overdue, still_open, upcoming], now) == [
        still_open,
        upcoming,
    ]


def test_overdue_window_does_not_block_assignment_after_reconcile() -> None:
    """A window that ended at noon must not hold BERTH-4 against a 12:15 arrival
    when ops require a 30-minute turnaround and it is already 13:00.
    """
    stale = BerthWindow("BERTH-4", "MV-PACIFIC", _utc(8), _utc(12))
    late_arrival = BerthWindow("BERTH-4", "MV-HORIZON", _utc(12, 15), _utc(16))
    buffer = timedelta(minutes=30)
    now = _utc(13)

    assert windows_overlap(stale, late_arrival, min_turnaround=buffer)
    assert find_conflicting_windows([stale], late_arrival, min_turnaround=buffer) == [
        stale
    ]
    assert find_conflicting_windows(
        [stale], late_arrival, min_turnaround=buffer, now=now
    ) == []

    check = check_berth_assignment(
        [stale], late_arrival, min_turnaround=buffer, now=now
    )
    assert check.allowed

    schedule = assign_berth([stale], late_arrival, min_turnaround=buffer, now=now)
    assert schedule == [late_arrival]


def test_overdue_check_rejects_mismatched_clock() -> None:
    window = BerthWindow("BERTH-1", "MV-ATLAS", _utc(8), _utc(12))
    with pytest.raises(ValueError, match="timezone-aware"):
        window_is_overdue(window, datetime(2026, 12, 9, 13, 0))
