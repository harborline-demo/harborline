"""Container terminal dwell time from gate-in / gate-out timestamps.

Yard boards use dwell hours to surface containers that have burned through
their free time before demurrage starts accruing.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable


@dataclass(frozen=True)
class ContainerStay:
    """A single container's occupancy at a terminal yard."""

    container_id: str
    gate_in: datetime
    gate_out: datetime | None = None

    def __post_init__(self) -> None:
        if self.gate_out is not None:
            if (self.gate_in.tzinfo is None) != (self.gate_out.tzinfo is None):
                raise ValueError(
                    "gate_in and gate_out must both be timezone-aware or both be naive"
                )
            if self.gate_out < self.gate_in:
                raise ValueError(
                    f"gate_out ({self.gate_out.isoformat()}) must not be before "
                    f"gate_in ({self.gate_in.isoformat()})"
                )


def _require_matching_clock(gate_in: datetime, as_of: datetime) -> None:
    if (gate_in.tzinfo is None) != (as_of.tzinfo is None):
        raise ValueError(
            "as_of must be timezone-aware when gate_in is timezone-aware, "
            "and naive when gate_in is naive"
        )


def dwell_duration(stay: ContainerStay, *, as_of: datetime | None = None) -> timedelta:
    """Return how long ``stay`` has occupied the yard.

    Closed stays (with ``gate_out``) return the full gate-in → gate-out span.
    Open stays require ``as_of`` and measure from gate-in to that instant.
    """
    if stay.gate_out is not None:
        return stay.gate_out - stay.gate_in
    if as_of is None:
        raise ValueError("as_of is required when gate_out has not been recorded")
    _require_matching_clock(stay.gate_in, as_of)
    if as_of < stay.gate_in:
        raise ValueError(
            f"as_of ({as_of.isoformat()}) must not be before "
            f"gate_in ({stay.gate_in.isoformat()})"
        )
    return as_of - stay.gate_in


def dwell_hours(stay: ContainerStay, *, as_of: datetime | None = None) -> float:
    """Return dwell duration in fractional hours for yard-board display."""
    return dwell_duration(stay, as_of=as_of).total_seconds() / 3600.0


def exceeds_free_time(
    stay: ContainerStay,
    free_time: timedelta,
    *,
    as_of: datetime | None = None,
) -> bool:
    """Return True when dwell has burned past the terminal's free-time allowance."""
    if free_time < timedelta(0):
        raise ValueError("free_time must be non-negative")
    return dwell_duration(stay, as_of=as_of) > free_time


def flag_over_free_time(
    stays: Iterable[ContainerStay],
    free_time: timedelta,
    *,
    as_of: datetime | None = None,
) -> list[ContainerStay]:
    """Return stays whose dwell exceeds ``free_time``, preserving input order."""
    return [
        stay
        for stay in stays
        if exceeds_free_time(stay, free_time, as_of=as_of)
    ]


def _require_non_negative_free_time(free_time: timedelta) -> None:
    if free_time < timedelta(0):
        raise ValueError("free_time must be non-negative")


def remaining_free_time(
    stay: ContainerStay,
    free_time: timedelta,
    *,
    as_of: datetime | None = None,
) -> timedelta:
    """Return unused free time remaining, or zero once the allowance is gone.

    A stay whose dwell equals ``free_time`` has no remaining allowance and is
    not yet billable, matching ``exceeds_free_time`` which treats equality as
    still inside free time.
    """
    _require_non_negative_free_time(free_time)
    remaining = free_time - dwell_duration(stay, as_of=as_of)
    return remaining if remaining > timedelta(0) else timedelta(0)


def remaining_free_hours(
    stay: ContainerStay,
    free_time: timedelta,
    *,
    as_of: datetime | None = None,
) -> float:
    """Return remaining free time in fractional hours for yard-board display."""
    return remaining_free_time(stay, free_time, as_of=as_of).total_seconds() / 3600.0


def billable_dwell(
    stay: ContainerStay,
    free_time: timedelta,
    *,
    as_of: datetime | None = None,
) -> timedelta:
    """Return dwell that has accrued after the free-time allowance is exhausted."""
    _require_non_negative_free_time(free_time)
    extra = dwell_duration(stay, as_of=as_of) - free_time
    return extra if extra > timedelta(0) else timedelta(0)


def billable_hours(
    stay: ContainerStay,
    free_time: timedelta,
    *,
    as_of: datetime | None = None,
) -> float:
    """Return billable dwell in fractional hours for demurrage-risk display."""
    return billable_dwell(stay, free_time, as_of=as_of).total_seconds() / 3600.0


def _require_non_negative_warning_window(warning_window: timedelta) -> None:
    if warning_window < timedelta(0):
        raise ValueError("warning_window must be non-negative")


def approaching_free_time_expiry(
    stay: ContainerStay,
    free_time: timedelta,
    warning_window: timedelta,
    *,
    as_of: datetime | None = None,
) -> bool:
    """Return True when a stay is still inside free time but close to expiry.

    A container with remaining free time at or below ``warning_window`` is
    flagged so dispatch can book a pickup before demurrage starts. Equality
    of dwell to ``free_time`` still counts as approaching: remaining time is
    zero, but the stay is not yet billable. Stays that have already gone past
    free time belong on the over-free-time list instead.
    """
    _require_non_negative_free_time(free_time)
    _require_non_negative_warning_window(warning_window)
    if exceeds_free_time(stay, free_time, as_of=as_of):
        return False
    return remaining_free_time(stay, free_time, as_of=as_of) <= warning_window


def flag_approaching_free_time_expiry(
    stays: Iterable[ContainerStay],
    free_time: timedelta,
    warning_window: timedelta,
    *,
    as_of: datetime | None = None,
) -> list[ContainerStay]:
    """Return stays approaching free-time expiry, preserving input order."""
    return [
        stay
        for stay in stays
        if approaching_free_time_expiry(
            stay, free_time, warning_window, as_of=as_of
        )
    ]
