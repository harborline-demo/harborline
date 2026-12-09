"""Berth window scheduling and overlap detection for vessel assignments."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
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
        if self.end <= self.start:
            raise ValueError(
                f"berth window end ({self.end.isoformat()}) must be after "
                f"start ({self.start.isoformat()})"
            )


def windows_overlap(first: BerthWindow, second: BerthWindow) -> bool:
    """Return True if two berth windows on the same berth overlap in time."""
    if first.berth_id != second.berth_id:
        return False
    return first.start <= second.end and second.start <= first.end


def find_conflicting_windows(
    existing: Iterable[BerthWindow],
    candidate: BerthWindow,
) -> list[BerthWindow]:
    """Return all existing berth windows that conflict with ``candidate``."""
    return [window for window in existing if windows_overlap(window, candidate)]


def assign_berth(
    existing: Iterable[BerthWindow],
    candidate: BerthWindow,
) -> list[BerthWindow]:
    """Validate and append a candidate vessel assignment to the berth schedule.

    Raises ``BerthConflictError`` if ``candidate`` overlaps any existing window
    on the same berth.
    """
    schedule = list(existing)
    conflicts = find_conflicting_windows(schedule, candidate)
    if conflicts:
        conflict = conflicts[0]
        raise BerthConflictError(
            f"berth {candidate.berth_id} is already assigned to {conflict.vessel_id} "
            f"from {conflict.start.isoformat()} to {conflict.end.isoformat()}; "
            f"cannot assign {candidate.vessel_id} "
            f"({candidate.start.isoformat()} to {candidate.end.isoformat()})"
        )
    schedule.append(candidate)
    return schedule
