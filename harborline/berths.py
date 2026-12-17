"""Berth window scheduling and overlap detection for vessel assignments."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable


class BerthConflictError(ValueError):
    """Raised when a candidate vessel assignment overlaps an existing berth window."""


@dataclass(frozen=True)
class BerthWindow:
    """A reserved time window for a vessel at a specific berth."""

    berth_id: str
    vessel_id: str
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if (self.start.tzinfo is None) != (self.end.tzinfo is None):
            raise ValueError(
                "berth window start and end must both be timezone-aware or both be naive"
            )
        if self.end <= self.start:
            raise ValueError(
                f"berth window end ({self.end.isoformat()}) must be after "
                f"start ({self.start.isoformat()})"
            )


@dataclass(frozen=True)
class AssignmentCheck:
    """Result of checking whether a candidate berth assignment can proceed."""

    allowed: bool
    conflicts: tuple[BerthWindow, ...] = ()
    reason: str | None = None


def _time_ranges_overlap(
    first: BerthWindow,
    second: BerthWindow,
    min_turnaround: timedelta = timedelta(0),
) -> bool:
    if min_turnaround < timedelta(0):
        raise ValueError("min_turnaround must be non-negative")
    # Half-open [start, end): a window that ends at T does not occupy the berth
    # at T, so the next vessel may start at T (or at T + min_turnaround).
    return (
        first.start < second.end + min_turnaround
        and second.start < first.end + min_turnaround
    )


def windows_overlap(
    first: BerthWindow,
    second: BerthWindow,
    *,
    min_turnaround: timedelta = timedelta(0),
) -> bool:
    """Return True if two berth windows on the same berth overlap in time.

    Windows are treated as half-open intervals ``[start, end)``. When
    ``min_turnaround`` is positive, windows separated by less than that
    duration are also treated as overlapping.
    """
    if first.berth_id != second.berth_id:
        return False
    return _time_ranges_overlap(first, second, min_turnaround=min_turnaround)


def vessels_conflict(first: BerthWindow, second: BerthWindow) -> bool:
    """Return True if the same vessel is scheduled for overlapping windows."""
    if first.vessel_id != second.vessel_id:
        return False
    return _time_ranges_overlap(first, second)


def _require_matching_clock(window: BerthWindow, now: datetime) -> None:
    if (window.start.tzinfo is None) != (now.tzinfo is None):
        raise ValueError(
            "now must be timezone-aware when berth windows are timezone-aware, "
            "and naive when berth windows are naive"
        )


def window_is_overdue(window: BerthWindow, now: datetime) -> bool:
    """Return True when ``now`` is at or after the window's scheduled end.

    Windows are half-open ``[start, end)``, so a vessel due to clear at ``end``
    no longer occupies the berth at that instant.
    """
    _require_matching_clock(window, now)
    return now >= window.end


def find_overdue_windows(
    windows: Iterable[BerthWindow],
    now: datetime,
) -> list[BerthWindow]:
    """Return berth windows whose scheduled end has already slipped past ``now``."""
    return [window for window in windows if window_is_overdue(window, now)]


def reconcile_overdue_windows(
    windows: Iterable[BerthWindow],
    now: datetime,
) -> list[BerthWindow]:
    """Drop assignments whose window has ended so the berth can be reused.

    Ops call this when a sailing slipped past its due time and the original
    row is still on the board. Remaining windows keep their original order.
    """
    return [window for window in windows if not window_is_overdue(window, now)]


def _active_windows(
    windows: Iterable[BerthWindow],
    now: datetime | None,
) -> list[BerthWindow]:
    items = list(windows)
    if now is None:
        return items
    return reconcile_overdue_windows(items, now)


def find_conflicting_windows(
    existing: Iterable[BerthWindow],
    candidate: BerthWindow,
    *,
    min_turnaround: timedelta = timedelta(0),
    now: datetime | None = None,
) -> list[BerthWindow]:
    """Return all existing berth windows that conflict with ``candidate``.

    A conflict occurs when an existing window overlaps ``candidate`` on the same
    berth (respecting ``min_turnaround``) or schedules the same vessel during an
    overlapping time range. When ``now`` is given, windows that have already
    ended are reconciled away and cannot block the candidate.
    """
    return [
        window
        for window in _active_windows(existing, now)
        if windows_overlap(window, candidate, min_turnaround=min_turnaround)
        or vessels_conflict(window, candidate)
    ]


def check_berth_assignment(
    existing: Iterable[BerthWindow],
    candidate: BerthWindow,
    *,
    min_turnaround: timedelta = timedelta(0),
    now: datetime | None = None,
) -> AssignmentCheck:
    """Run a non-raising pre-flight overlap check before assigning a vessel."""
    conflicts = tuple(
        find_conflicting_windows(
            existing, candidate, min_turnaround=min_turnaround, now=now
        )
    )
    if not conflicts:
        return AssignmentCheck(allowed=True)

    first = conflicts[0]
    if first.berth_id == candidate.berth_id:
        reason = (
            f"berth {candidate.berth_id} is already assigned to {first.vessel_id} "
            f"from {first.start.isoformat()} to {first.end.isoformat()}; "
            f"cannot assign {candidate.vessel_id} "
            f"({candidate.start.isoformat()} to {candidate.end.isoformat()})"
        )
    else:
        reason = (
            f"vessel {candidate.vessel_id} is already assigned to berth {first.berth_id} "
            f"from {first.start.isoformat()} to {first.end.isoformat()}; "
            f"cannot double-book at berth {candidate.berth_id} "
            f"({candidate.start.isoformat()} to {candidate.end.isoformat()})"
        )
    return AssignmentCheck(allowed=False, conflicts=conflicts, reason=reason)


def detect_schedule_overlaps(
    windows: Iterable[BerthWindow],
    *,
    min_turnaround: timedelta = timedelta(0),
) -> list[tuple[BerthWindow, BerthWindow]]:
    """Return all conflicting window pairs within a schedule."""
    items = list(windows)
    overlaps: list[tuple[BerthWindow, BerthWindow]] = []
    for idx, first in enumerate(items):
        for second in items[idx + 1 :]:
            if windows_overlap(first, second, min_turnaround=min_turnaround) or vessels_conflict(
                first, second
            ):
                overlaps.append((first, second))
    return overlaps


def assign_berth(
    existing: Iterable[BerthWindow],
    candidate: BerthWindow,
    *,
    min_turnaround: timedelta = timedelta(0),
    now: datetime | None = None,
) -> list[BerthWindow]:
    """Validate and append a candidate vessel assignment to the berth schedule.

    Raises ``BerthConflictError`` if ``candidate`` overlaps any existing window
    on the same berth or double-books the same vessel. When ``now`` is given,
    overdue windows are reconciled out of the returned schedule first.
    """
    schedule = _active_windows(existing, now)
    check = check_berth_assignment(
        schedule, candidate, min_turnaround=min_turnaround, now=now
    )
    if not check.allowed:
        raise BerthConflictError(check.reason or "berth window conflict")
    schedule.append(candidate)
    return schedule
