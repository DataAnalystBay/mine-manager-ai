"""
Mine Dispatch measurement rules as pure functions (no database).

Every Dispatch page follows these (context doc section 4). They are
unit-tested on their own in test_dispatch_rules.py; the services in
later phases (trips, delays, reports) call them instead of repeating
the arithmetic.

Missing is not zero: when an input is unknown the result is None, and
the caller shows what is missing instead of a number.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Iterable, Optional, Sequence
from zoneinfo import ZoneInfo


UTC = timezone.utc


# ------------------------------------------------------------
# Nominal tonnes and dated load factors
# ------------------------------------------------------------

@dataclass(frozen=True)
class FactorRow:
    id: int
    tonnes: Decimal
    valid_from: date
    is_void: bool = False


def pick_load_factor(factors: Iterable[FactorRow], on_date: date) -> Optional[FactorRow]:
    """
    The factor valid on `on_date`: the non-void row with the latest
    valid_from on or before that date. None when there is none.
    """

    candidates = [f for f in factors if not f.is_void and f.valid_from <= on_date]
    if not candidates:
        return None
    return max(candidates, key=lambda f: (f.valid_from, f.id))


def nominal_tonnes(trips: int, factor_tonnes: Optional[Decimal]) -> Optional[Decimal]:
    """Nominal tonnes = trips × load factor; None when no factor is set."""

    if factor_tonnes is None:
        return None
    return Decimal(trips) * Decimal(str(factor_tonnes))


def factor_fits_payload(factor_tonnes: Decimal, payload_t: Optional[Decimal]) -> bool:
    """A load factor may not exceed the truck's rated payload (when known)."""

    if payload_t is None:
        return True
    return Decimal(str(factor_tonnes)) <= Decimal(str(payload_t))


# ------------------------------------------------------------
# Shift windows
# ------------------------------------------------------------

def crosses_midnight(start: time, end: time) -> bool:
    return end <= start


def shift_window(shift_date: date, start: time, end: time, zone: ZoneInfo) -> tuple[datetime, datetime]:
    """
    UTC start and end of a shift that starts on `shift_date` (site-local).
    A shift whose end is not after its start ends the next day.
    """

    local_start = datetime.combine(shift_date, start, tzinfo=zone)
    end_date = shift_date + timedelta(days=1) if crosses_midnight(start, end) else shift_date
    local_end = datetime.combine(end_date, end, tzinfo=zone)
    return local_start.astimezone(UTC), local_end.astimezone(UTC)


def shift_minutes(start: time, end: time) -> int:
    """Length of a shift pattern in minutes (12 h → 720)."""

    s = start.hour * 60 + start.minute
    e = end.hour * 60 + end.minute
    return (e - s) % (24 * 60) or 24 * 60


# ------------------------------------------------------------
# Time model
# ------------------------------------------------------------

@dataclass(frozen=True)
class TimeModel:
    """
    Total = worked + operating + planned + technical (equipment-minutes).
    """

    total: float
    operating: float
    planned: float
    technical: float

    @property
    def worked(self) -> float:
        return self.total - self.operating - self.planned - self.technical

    @property
    def availability(self) -> Optional[float]:
        return availability(self.total, self.technical)

    @property
    def utilisation(self) -> Optional[float]:
        return utilisation(self.worked, self.total, self.technical)


def time_model(total: float, operating: float, planned: float, technical: float) -> TimeModel:
    if min(total, operating, planned, technical) < 0:
        raise ValueError("Time model minutes cannot be negative")
    if operating + planned + technical > total:
        raise ValueError("Delays are longer than the total time")
    return TimeModel(total=total, operating=operating, planned=planned, technical=technical)


def availability(total: float, technical: float) -> Optional[float]:
    """Availability = (total − technical) ÷ total."""

    if total is None or technical is None or total <= 0:
        return None
    return (total - technical) / total


def utilisation(worked: float, total: float, technical: float) -> Optional[float]:
    """Utilisation = worked ÷ (total − technical)."""

    if worked is None or total is None or technical is None:
        return None
    available = total - technical
    if available <= 0:
        return None
    return worked / available


# ------------------------------------------------------------
# Cycles and match factor
# ------------------------------------------------------------

def load_to_load_cycles(load_times: Sequence[datetime]) -> list[float]:
    """
    Minutes between consecutive loads of one truck in one shift
    (cycle time without GPS). The first load has no cycle.
    """

    ordered = sorted(load_times)
    return [
        (later - earlier).total_seconds() / 60.0
        for earlier, later in zip(ordered, ordered[1:])
    ]


def match_factor(
    trucks: int,
    load_time_min: Optional[float],
    cycle_without_queue_min: Optional[float],
) -> Optional[float]:
    """
    Match factor = trucks × load time ÷ truck cycle without queue, per
    excavator. Below 1 the excavator waits; above 1 trucks queue.
    No trucks → 0.0. Unknown load time or cycle → None (not measured).
    """

    if trucks == 0:
        return 0.0
    if load_time_min is None or cycle_without_queue_min is None:
        return None
    if cycle_without_queue_min <= 0 or load_time_min <= 0:
        return None
    return trucks * load_time_min / cycle_without_queue_min


# ------------------------------------------------------------
# Plan so far
# ------------------------------------------------------------

def plan_so_far(planned_total: float, elapsed_working_min: float, total_working_min: float) -> Optional[float]:
    """
    The part of the shift plan that falls in the working time already
    passed (planned delays are left out of both times by the caller).
    """

    if planned_total is None or total_working_min is None or total_working_min <= 0:
        return None
    share = min(max(elapsed_working_min, 0.0), total_working_min) / total_working_min
    return planned_total * share
