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


# ------------------------------------------------------------
# Delay minutes (one machine)
# ------------------------------------------------------------

@dataclass(frozen=True)
class DelaySpan:
    start: datetime
    end: Optional[datetime]  # None = still running
    category: str


# When delays overlap on one machine, each minute counts once.
CATEGORY_PRIORITY = ("technical", "planned", "operating")


def _merge(spans: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    merged: list[tuple[datetime, datetime]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _subtract(span: tuple[datetime, datetime], taken: list[tuple[datetime, datetime]]):
    pieces = [span]
    for cut_start, cut_end in taken:
        next_pieces = []
        for start, end in pieces:
            if cut_end <= start or cut_start >= end:
                next_pieces.append((start, end))
                continue
            if start < cut_start:
                next_pieces.append((start, cut_start))
            if cut_end < end:
                next_pieces.append((cut_end, end))
        pieces = next_pieces
    return pieces


def allocate_delay_minutes(
    spans: Iterable[DelaySpan],
    window_start: datetime,
    window_end: datetime,
) -> dict[str, float]:
    """
    Minutes per category for one machine inside a time window. Delays
    are clipped to the window, a running delay runs to the window's end,
    and overlapping time counts once (technical, then planned, then
    operating).
    """

    result = {category: 0.0 for category in CATEGORY_PRIORITY}
    spans = list(spans)
    taken: list[tuple[datetime, datetime]] = []
    for category in CATEGORY_PRIORITY:
        clipped = []
        for span in spans:
            if span.category != category:
                continue
            start = max(span.start, window_start)
            end = min(span.end or window_end, window_end)
            if end > start:
                clipped.append((start, end))
        for piece in _merge(clipped):
            for start, end in _subtract(piece, taken):
                result[category] += (end - start).total_seconds() / 60.0
                taken = _merge(taken + [(start, end)])
    return result


def clipped_minutes(
    start: datetime,
    end: Optional[datetime],
    window_start: datetime,
    window_end: datetime,
) -> float:
    """Minutes of one delay inside a window; a running delay runs to the window's end."""

    start = max(start, window_start)
    end = min(end or window_end, window_end)
    return max((end - start).total_seconds() / 60.0, 0.0)


# ------------------------------------------------------------
# Computed delays: waiting for trucks, queue (decision T8)
# ------------------------------------------------------------

def excavator_waiting_minutes(load_times: Sequence[datetime], load_time_min: Optional[float]) -> Optional[float]:
    """
    Minutes an excavator waited for trucks: the gaps between its
    consecutive loads beyond the time one load takes. Measured from
    the load log. None when the load time is unknown.
    """

    if load_time_min is None:
        return None
    return sum(max(0.0, gap - load_time_min) for gap in load_to_load_cycles(load_times))


def median(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


# Cycles needed before a route's own median replaces its set minimum.
MIN_REFERENCE_CYCLES = 5


def reference_cycle(cycles: Sequence[float], route_min: Optional[float]) -> Optional[float]:
    """
    A route's cycle without queue: the median of its observed cycles
    once there are enough, otherwise the route's set minimum.
    """

    if len(cycles) >= MIN_REFERENCE_CYCLES:
        return median(cycles)
    return route_min


def estimated_queue_minutes(
    cycle_min: Optional[float],
    reference_min: Optional[float],
    excavator_was_idle: bool,
) -> float:
    """
    Decision T8: a truck's queue is max(0, cycle − reference), counted
    only while the excavator had no idle gap (if the excavator was
    waiting, nobody was queueing). Always shown as an estimate ("≈")
    unless driver-phone or GPS events measure it.
    """

    if cycle_min is None or reference_min is None or excavator_was_idle:
        return 0.0
    return max(0.0, cycle_min - reference_min)


# ------------------------------------------------------------
# Trip checks
# ------------------------------------------------------------

FLAG_POSSIBLE_DUPLICATE = "possible_duplicate"
FLAG_CYCLE_BELOW_MIN = "cycle_below_min"
FLAG_CYCLE_ABOVE_MAX = "cycle_above_max"
FLAG_ASSIGNMENT_MISMATCH = "assignment_mismatch"
FLAG_NOT_IN_PLAN = "not_in_plan"
FLAG_EQUIPMENT_IN_DELAY = "equipment_in_delay"
FLAG_AFTER_APPROVAL = "after_approval"
FLAG_NO_LOAD_FACTOR = "no_load_factor"
FLAG_CLOCK_ADJUSTED = "clock_adjusted"
FLAG_OVERLAP = "overlap"

# Flags that send a record to the Review tab. no_load_factor and
# clock_adjusted are shown but do not need a person to check the trip.
REVIEW_FLAGS = frozenset({
    FLAG_POSSIBLE_DUPLICATE,
    FLAG_CYCLE_BELOW_MIN,
    FLAG_CYCLE_ABOVE_MAX,
    FLAG_ASSIGNMENT_MISMATCH,
    FLAG_NOT_IN_PLAN,
    FLAG_EQUIPMENT_IN_DELAY,
    FLAG_AFTER_APPROVAL,
    FLAG_OVERLAP,
})


def needs_review(flags: Iterable[str]) -> bool:
    return any(flag in REVIEW_FLAGS for flag in flags)


def cycle_flag(
    cycle_min: Optional[float],
    route_min: Optional[float],
    route_max: Optional[float],
    spans_delay: bool = False,
) -> Optional[str]:
    """
    A load-to-load cycle outside the route's limits. A cycle containing
    a recorded delay is expected to be long, so it is not flagged.
    """

    if cycle_min is None or spans_delay:
        return None
    if route_min is not None and cycle_min < route_min:
        return FLAG_CYCLE_BELOW_MIN
    if route_max is not None and cycle_min > route_max:
        return FLAG_CYCLE_ABOVE_MAX
    return None


def is_possible_duplicate(minutes_since_previous: Optional[float], interval_min: float) -> bool:
    """Same truck at the same loader sooner than the shortest load time."""

    return minutes_since_previous is not None and minutes_since_previous < interval_min
