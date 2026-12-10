"""Tests for berth window overlap detection and vessel assignment."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from harborline.berths import (
    BerthConflictError,
    BerthWindow,
    assign_berth,
    find_conflicting_windows,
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
    first = BerthWindow("BERTH-4", "MV-PACIFIC", _utc(8), _utc(12))
    second = BerthWindow("BERTH-4", "MV-HORIZON", _utc(12), _utc(16))

    assert not windows_overlap(first, second)
    assert not windows_overlap(second, first)
    assert find_conflicting_windows([first], second) == []
    schedule = assign_berth([first], second)
    assert schedule == [first, second]
