"""Yard-board snapshot that classifies stays into free-time lanes.

Dispatch works a single ranked board: overdue containers first, then those
approaching expiry, then stays still inside free time. Each row carries the
remaining allowance and the current demurrage estimate so the lanes can
render without a second pass over the dwell helpers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, Literal

from harborline.demurrage import DemurrageTariff, estimate_demurrage
from harborline.dwell import (
    ContainerStay,
    approaching_free_time_expiry,
    dwell_duration,
    remaining_free_hours,
)

YardLane = Literal["inside", "approaching", "overdue"]

LANE_INSIDE: YardLane = "inside"
LANE_APPROACHING: YardLane = "approaching"
LANE_OVERDUE: YardLane = "overdue"

# Lower rank is more urgent on the morning dispatch board.
_LANE_URGENCY: dict[YardLane, int] = {
    LANE_OVERDUE: 0,
    LANE_APPROACHING: 1,
    LANE_INSIDE: 2,
}


@dataclass(frozen=True)
class YardBoardRow:
    """One container stay as rendered on the yard board."""

    container_id: str
    lane: YardLane
    remaining_free_hours: float
    demurrage_amount: float
    currency: str


def _require_non_negative_free_time(free_time: timedelta) -> None:
    if free_time < timedelta(0):
        raise ValueError("free_time must be non-negative")


def _require_non_negative_warning_window(warning_window: timedelta) -> None:
    if warning_window < timedelta(0):
        raise ValueError("warning_window must be non-negative")


def classify_free_time_lane(
    stay: ContainerStay,
    free_time: timedelta,
    warning_window: timedelta,
    *,
    as_of: datetime | None = None,
) -> YardLane:
    """Return the yard-board lane for ``stay``.

    Overdue stays have used the full free-time allowance. Approaching stays
    are still inside free time but have remaining allowance at or below
    ``warning_window``. Once remaining free time is already zero the row is
    treated as overdue so dispatch can work it immediately, even if
    demurrage has not started yet.
    """
    _require_non_negative_free_time(free_time)
    _require_non_negative_warning_window(warning_window)
    # Remaining free time is already zero once dwell meets the allowance.
    if dwell_duration(stay, as_of=as_of) >= free_time:
        return LANE_OVERDUE
    if approaching_free_time_expiry(
        stay, free_time, warning_window, as_of=as_of
    ):
        return LANE_APPROACHING
    return LANE_INSIDE


def build_yard_board(
    stays: Iterable[ContainerStay],
    free_time: timedelta,
    warning_window: timedelta,
    tariff: DemurrageTariff,
    *,
    as_of: datetime | None = None,
) -> list[YardBoardRow]:
    """Build yard-board rows for ``stays``, preserving input order."""
    rows: list[YardBoardRow] = []
    for stay in stays:
        lane = classify_free_time_lane(
            stay, free_time, warning_window, as_of=as_of
        )
        estimate = estimate_demurrage(stay, free_time, tariff, as_of=as_of)
        rows.append(
            YardBoardRow(
                container_id=stay.container_id,
                lane=lane,
                remaining_free_hours=remaining_free_hours(
                    stay, free_time, as_of=as_of
                ),
                demurrage_amount=estimate.amount,
                currency=estimate.currency,
            )
        )
    return rows


def _dispatch_sort_key(row: YardBoardRow) -> tuple[int, float, float, str]:
    """Return the dispatch ranking key for a yard-board row.

    Overdue rows with a higher demurrage amount come first. Approaching and
    inside rows with fewer remaining free hours come first. Container id is
    the final tie-break so a refresh does not reshuffle equal rows.
    """
    try:
        lane_rank = _LANE_URGENCY[row.lane]
    except KeyError as exc:
        raise ValueError(f"unknown yard-board lane {row.lane!r}") from exc
    if row.lane == LANE_OVERDUE:
        return (lane_rank, -row.demurrage_amount, 0.0, row.container_id)
    return (lane_rank, 0.0, row.remaining_free_hours, row.container_id)


def sort_yard_board(rows: Iterable[YardBoardRow]) -> list[YardBoardRow]:
    """Return ``rows`` ranked for dispatch without mutating the input."""
    return sorted(rows, key=_dispatch_sort_key)


def build_ranked_yard_board(
    stays: Iterable[ContainerStay],
    free_time: timedelta,
    warning_window: timedelta,
    tariff: DemurrageTariff,
    *,
    as_of: datetime | None = None,
) -> list[YardBoardRow]:
    """Build yard-board rows and rank them for the morning dispatch board."""
    return sort_yard_board(
        build_yard_board(
            stays,
            free_time,
            warning_window,
            tariff,
            as_of=as_of,
        )
    )
