"""Yard-board snapshot that classifies stays into free-time lanes.

Dispatch works a single sorted board: containers still inside free time,
those approaching expiry, and those already overdue. Each row carries the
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

    Overdue stays have burned past the free-time allowance. Approaching stays
    are still inside free time but have remaining allowance at or below
    ``warning_window``. Equality of dwell to ``free_time`` is still inside
    free time: remaining hours are zero, demurrage has not started, and the
    row belongs on the approaching lane rather than overdue.
    """
    _require_non_negative_free_time(free_time)
    _require_non_negative_warning_window(warning_window)
    # Treat a stay that has used the full allowance as overdue so the board
    # can highlight it before the next clock tick. Remaining free time is
    # already zero at that instant.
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
