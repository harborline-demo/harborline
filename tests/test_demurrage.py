"""Tests for demurrage estimates derived from billable dwell."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from harborline.demurrage import (
    DemurrageTariff,
    billable_days,
    estimate_demurrage,
)
from harborline.dwell import ContainerStay


def _utc(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


TARIFF = DemurrageTariff(daily_rate=150.0, currency="USD")
FREE = timedelta(hours=48)


def test_stay_inside_free_time_has_no_demurrage() -> None:
    stay = ContainerStay("HLCU1234567", _utc(10, 8), _utc(11, 8))  # 24h dwell
    assert billable_days(stay, FREE) == 0
    estimate = estimate_demurrage(stay, FREE, TARIFF)
    assert estimate.billable_days == 0
    assert estimate.amount == 0.0
    assert estimate.currency == "USD"


def test_dwell_equal_to_free_time_is_not_yet_billed() -> None:
    stay = ContainerStay("HLCU1234567", _utc(8, 8), _utc(10, 8))  # 48h dwell
    assert billable_days(stay, FREE) == 0
    assert estimate_demurrage(stay, FREE, TARIFF).amount == 0.0


def test_one_full_billable_day_charges_the_daily_rate() -> None:
    stay = ContainerStay("HLCU7654321", _utc(8, 8), _utc(11, 8))  # 72h dwell, 24h billed
    assert billable_days(stay, FREE) == 1
    estimate = estimate_demurrage(stay, FREE, TARIFF)
    assert estimate.billable_days == 1
    assert estimate.amount == 150.0
    assert estimate.container_id == "HLCU7654321"


def test_started_partial_billable_day_charges_one_daily_rate() -> None:
    stay = ContainerStay("HLCU7654321", _utc(8, 8), _utc(10, 12))  # 52h dwell, 4h billed
    assert billable_days(stay, FREE) == 1
    estimate = estimate_demurrage(stay, FREE, TARIFF)
    assert estimate.billable_days == 1
    assert estimate.amount == 150.0


def test_hours_into_a_second_billable_day_charge_two_daily_rates() -> None:
    stay = ContainerStay("HLCU7654321", _utc(8, 8), _utc(11, 10))  # 74h dwell, 26h billed
    assert billable_days(stay, FREE) == 2
    assert estimate_demurrage(stay, FREE, TARIFF).amount == 300.0


def test_two_full_billable_days_charge_twice_the_daily_rate() -> None:
    stay = ContainerStay("HLCU7654321", _utc(7, 8), _utc(11, 8))  # 96h dwell, 48h billed
    assert billable_days(stay, FREE) == 2
    assert estimate_demurrage(stay, FREE, TARIFF).amount == 300.0


def test_open_stay_requires_as_of() -> None:
    stay = ContainerStay("HLCU7654321", _utc(8, 8))
    with pytest.raises(ValueError, match="as_of is required"):
        billable_days(stay, FREE)
    with pytest.raises(ValueError, match="as_of is required"):
        estimate_demurrage(stay, FREE, TARIFF)

    assert billable_days(stay, FREE, as_of=_utc(11, 8)) == 1
    assert estimate_demurrage(stay, FREE, TARIFF, as_of=_utc(11, 8)).amount == 150.0


def test_negative_daily_rate_rejected() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        DemurrageTariff(daily_rate=-1.0)


def test_blank_currency_rejected() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        DemurrageTariff(daily_rate=150.0, currency="  ")
