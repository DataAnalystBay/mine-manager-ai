"""
Fill validation rules (Target Design boards M1/M2 and 07).

Pure functions: no database access, so every rule is unit-tested
on its own. The transaction service loads the inputs and stores
the result.

Principle: investigate, never accuse. A rule raises a flag for a
supervisor to review; it never labels a person.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional


# Codes returned to the UI. The frontend maps each code to a
# Mongolian / English message.
BLOCK_LITRES_NOT_POSITIVE = "litres_not_positive"
BLOCK_OVER_TANK_CAPACITY = "over_tank_capacity"
BLOCK_METER_REQUIRED = "meter_required"
BLOCK_IN_FUTURE = "occurred_in_future"

FLAG_POSSIBLE_DUPLICATE = "possible_duplicate"
FLAG_METER_BACKWARDS = "meter_backwards"
FLAG_METER_NOT_MOVING = "meter_not_moving"
FLAG_METER_BROKEN = "meter_broken"
FLAG_LATE_ENTRY = "late_entry"

# Deliveries (Phase 2): received litres (by dip) vs the invoice.
FLAG_DELIVERY_SHORT = "delivery_short"
FLAG_DELIVERY_OVER = "delivery_over"

# Imports: a historical fill with no meter reading.
FLAG_METER_MISSING = "meter_missing"

ALL_FLAGS = (
    FLAG_POSSIBLE_DUPLICATE,
    FLAG_METER_BACKWARDS,
    FLAG_METER_NOT_MOVING,
    FLAG_METER_BROKEN,
    FLAG_LATE_ENTRY,
    FLAG_DELIVERY_SHORT,
    FLAG_DELIVERY_OVER,
    FLAG_METER_MISSING,
)

FUTURE_GRACE = timedelta(minutes=5)


@dataclass(frozen=True)
class FillRules:
    duplicate_window_min: int = 10
    late_entry_hours: int = 24


@dataclass(frozen=True)
class EquipmentInfo:
    fuel_tank_l: Optional[Decimal]
    usage_meter: str = "hours"
    baseline_lph: Optional[Decimal] = None


@dataclass(frozen=True)
class PriorFill:
    occurred_at: datetime
    litres: Decimal
    meter: Optional[Decimal]


@dataclass(frozen=True)
class FillInput:
    occurred_at: datetime
    litres: Decimal
    meter: Optional[Decimal]
    meter_broken: bool = False


@dataclass
class FillCheck:
    blocked: bool = False
    block_code: Optional[str] = None
    flags: list[str] = field(default_factory=list)
    meter_since_last: Optional[Decimal] = None
    rate_since_last: Optional[Decimal] = None
    baseline: Optional[Decimal] = None
    rate_unit: str = "l_per_h"

    @property
    def status(self) -> str:
        return "needs_review" if self.flags else "validated"

    def as_dict(self) -> dict:
        return {
            "blocked": self.blocked,
            "block_code": self.block_code,
            "flags": list(self.flags),
            "status": self.status,
            "meter_since_last": _num(self.meter_since_last),
            "rate_since_last": _num(self.rate_since_last),
            "baseline": _num(self.baseline),
            "rate_unit": self.rate_unit,
        }


def _num(value: Optional[Decimal]) -> Optional[float]:
    return None if value is None else float(value)


def _same_litres(a: Decimal, b: Decimal) -> bool:
    return abs(Decimal(a) - Decimal(b)) < Decimal("0.05")


def check_fill(
    fill: FillInput,
    equipment: EquipmentInfo,
    previous: Optional[PriorFill],
    nearby: list[PriorFill],
    rules: FillRules,
    now: datetime,
    recorded_at: Optional[datetime] = None,
) -> FillCheck:
    """
    Run every fill rule.

    previous: the latest earlier fill for the same machine with a
        meter reading, or None for the machine's first fill.
    nearby: fills for the same machine within the duplicate window
        (either side of fill.occurred_at).
    """

    result = FillCheck(
        baseline=equipment.baseline_lph,
        rate_unit="l_per_100km" if equipment.usage_meter == "km" else "l_per_h",
    )

    litres = Decimal(fill.litres)

    if litres <= 0:
        result.blocked = True
        result.block_code = BLOCK_LITRES_NOT_POSITIVE
        return result

    if (
        equipment.fuel_tank_l is not None
        and litres > Decimal(equipment.fuel_tank_l)
    ):
        result.blocked = True
        result.block_code = BLOCK_OVER_TANK_CAPACITY
        return result

    if fill.occurred_at > now + FUTURE_GRACE:
        result.blocked = True
        result.block_code = BLOCK_IN_FUTURE
        return result

    if fill.meter is None and not fill.meter_broken:
        result.blocked = True
        result.block_code = BLOCK_METER_REQUIRED
        return result

    # --- Duplicates: same machine, same litres, inside the window.
    window = timedelta(minutes=rules.duplicate_window_min)
    for other in nearby:
        if (
            abs(other.occurred_at - fill.occurred_at) <= window
            and _same_litres(other.litres, litres)
        ):
            result.flags.append(FLAG_POSSIBLE_DUPLICATE)
            break

    # --- Meter checks and the fill-to-fill rate.
    if fill.meter_broken:
        result.flags.append(FLAG_METER_BROKEN)
    elif previous is not None and previous.meter is not None:
        current = Decimal(fill.meter)
        prior = Decimal(previous.meter)

        if current < prior:
            result.flags.append(FLAG_METER_BACKWARDS)
        elif current == prior:
            result.flags.append(FLAG_METER_NOT_MOVING)
        else:
            delta = current - prior
            result.meter_since_last = delta
            if equipment.usage_meter == "km":
                result.rate_since_last = (litres / delta * 100).quantize(Decimal("0.1"))
            else:
                result.rate_since_last = (litres / delta).quantize(Decimal("0.1"))

    # --- Late entry. A fill saved on the phone while offline counts from
    # the moment it was saved there (recorded_at), not from when it reached
    # the server — if that moment is plausible.
    entered = now
    if recorded_at is not None and fill.occurred_at - FUTURE_GRACE <= recorded_at <= now + FUTURE_GRACE:
        entered = recorded_at
    if entered - fill.occurred_at > timedelta(hours=rules.late_entry_hours):
        result.flags.append(FLAG_LATE_ENTRY)

    return result
