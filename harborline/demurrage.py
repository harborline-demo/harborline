"""Demurrage charge estimates from billable container dwell.

Yard boards convert billed dwell hours into a started-day charge using the
terminal tariff. Free time is not billed; once it is exhausted, each started
24-hour period accrues another day's rate.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import ceil

from harborline.dwell import ContainerStay, billable_hours


@dataclass(frozen=True)
class DemurrageTariff:
    """Daily demurrage rate posted for a terminal."""

    daily_rate: float
    currency: str = "USD"

    def __post_init__(self) -> None:
        if self.daily_rate < 0:
            raise ValueError("daily_rate must be non-negative")
        if not str(self.currency).strip():
            raise ValueError("currency must be a non-empty string")


@dataclass(frozen=True)
class DemurrageEstimate:
    """Yard-board estimate of demurrage accrued on a single stay."""

    container_id: str
    billable_days: int
    daily_rate: float
    amount: float
    currency: str


def billable_days(
    stay: ContainerStay,
    free_time: timedelta,
    *,
    as_of: datetime | None = None,
) -> int:
    """Return started 24-hour periods of dwell that are billable after free time."""
    hours = billable_hours(stay, free_time, as_of=as_of)
    if hours <= 0:
        return 0
    return ceil(hours / 24)


def estimate_demurrage(
    stay: ContainerStay,
    free_time: timedelta,
    tariff: DemurrageTariff,
    *,
    as_of: datetime | None = None,
) -> DemurrageEstimate:
    """Estimate demurrage as billable days times the terminal daily rate."""
    days = billable_days(stay, free_time, as_of=as_of)
    amount = round(days * float(tariff.daily_rate), 2)
    return DemurrageEstimate(
        container_id=stay.container_id,
        billable_days=days,
        daily_rate=float(tariff.daily_rate),
        amount=amount,
        currency=str(tariff.currency).strip(),
    )
