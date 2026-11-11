"""
Fuel consumption and baselines (Target Design board 04).

Consumption here is *dispensed* fuel, measured fill to fill — not fuel
burned. For a unit and a period:

    hours run = last good meter reading in the period
                − meter at the last good fill before the period
    L/h       = litres of every fill after that anchor up to the last
                good reading ÷ hours run

Void fills are left out. Fills whose meter is broken add litres but no
reading. A unit whose meter does not move gets no number, only the
reason ("missing is not zero").

Baseline per unit: an admin's figure (manual or manufacturer) wins;
otherwise the class median of fill-to-fill rates over the last 30 days
of validated fills, once a class has at least MIN_BASELINE_RATES rates.

Haul L/t is site level: haul-truck litres ÷ (ore + waste tonnes) from the
production report. Tonnes per machine need Mine Dispatch.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from statistics import median
from typing import Iterable, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.equipment import Equipment
from app.models.fuel import FuelTransaction
from app.services.fuel import telematics
from app.services.fuel.common import as_utc, local_date, local_day_bounds, site_zone
from app.services.fuel.setup_service import get_settings, price_on

logger = logging.getLogger(__name__)

BASELINE_DAYS = 30
MIN_BASELINE_RATES = 5
WATCH_PCT = 8.0
HAUL_CLASS = "haul_truck"
DEFAULT_DAY_START = time(8, 0)
DEFAULT_DAY_END = time(20, 0)
VALIDATED = ("validated", "corrected")


# ------------------------------------------------------------
# Fill rows (plain data, so the maths is testable without a database)
# ------------------------------------------------------------

@dataclass
class Fill:
    id: int
    equipment_id: int
    at: datetime          # UTC
    litres: float
    meter: Optional[float]  # hour meter or odometer, None when broken/missing
    status: str
    flags: list = field(default_factory=list)
    tank_id: Optional[int] = None
    attendant_id: Optional[int] = None


def _meter_of(row: FuelTransaction, usage_meter: str) -> Optional[float]:
    if row.meter_broken:
        return None
    value = row.odometer if usage_meter == "km" else row.hour_meter
    return float(value) if value is not None else None


def load_fills(
    db: Session,
    tenant: dict,
    start: datetime,
    end: datetime,
    equipment: dict[int, Equipment],
    lookback_days: int = 60,
) -> dict[int, list[Fill]]:
    """Non-void fills per unit, ordered, from `lookback_days` before
    `start` (to find each unit's anchor) up to `end`."""

    rows = (
        db.query(FuelTransaction)
        .filter(
            FuelTransaction.company_id == tenant["company_id"],
            FuelTransaction.mine_id == tenant["mine_id"],
            FuelTransaction.txn_type == "fill",
            FuelTransaction.status != "void",
            FuelTransaction.occurred_at >= start - timedelta(days=lookback_days),
            FuelTransaction.occurred_at < end,
        )
        .order_by(FuelTransaction.equipment_id, FuelTransaction.occurred_at, FuelTransaction.id)
        .all()
    )
    out: dict[int, list[Fill]] = {}
    for row in rows:
        unit = equipment.get(row.equipment_id)
        if unit is None:
            continue
        out.setdefault(row.equipment_id, []).append(
            Fill(
                id=row.id,
                equipment_id=row.equipment_id,
                at=as_utc(row.occurred_at),
                litres=float(row.litres),
                meter=_meter_of(row, unit.usage_meter),
                status=row.status,
                flags=list(row.flags or []),
                tank_id=row.tank_id,
                attendant_id=row.attendant_user_id,
            )
        )
    return out


# ------------------------------------------------------------
# Pure maths
# ------------------------------------------------------------

@dataclass
class UnitPeriod:
    litres: float              # every fill in the period
    rate: Optional[float]      # L/h (or L/100 km); None when not measurable
    hours: Optional[float]     # meter travelled behind `rate`
    rate_litres: float         # litres behind `rate`
    fills: int
    reason: Optional[str] = None   # why there is no rate
    reason_since: Optional[datetime] = None
    anchor_at: Optional[datetime] = None   # the readings behind `hours`
    last_at: Optional[datetime] = None


def unit_period(fills: list[Fill], start: datetime, end: datetime, per_km: bool = False) -> UnitPeriod:
    """L/h for one unit over [start, end). `fills` is ordered and may
    start before `start` (those set the anchor)."""

    inside = [f for f in fills if start <= f.at < end]
    litres = sum(f.litres for f in inside)
    if not inside:
        return UnitPeriod(litres=0.0, rate=None, hours=None, rate_litres=0.0, fills=0, reason="no_fills")

    before = [f for f in fills if f.at < start and f.meter is not None]
    good_inside = [f for f in inside if f.meter is not None]
    if not good_inside:
        return UnitPeriod(litres, None, None, 0.0, len(inside), reason="meter_broken")

    anchor = before[-1] if before else good_inside[0]
    last = good_inside[-1]
    if anchor is last:
        return UnitPeriod(litres, None, None, 0.0, len(inside), reason="not_enough_fills")

    travelled = last.meter - anchor.meter
    if travelled <= 0:
        stuck = [f for f in inside if "meter_not_moving" in f.flags or "meter_backwards" in f.flags]
        since = stuck[0].at if stuck else anchor.at
        return UnitPeriod(litres, None, None, 0.0, len(inside), reason="meter_not_moving", reason_since=since)

    # Every fill after the anchor up to the last good reading, including
    # broken-meter fills in between (their fuel was still used).
    first_index = next(i for i, f in enumerate(fills) if f is anchor)
    last_index = next(i for i, f in enumerate(fills) if f is last)
    rate_litres = sum(f.litres for f in fills[first_index + 1:last_index + 1])
    rate = rate_litres / travelled * (100 if per_km else 1)
    return UnitPeriod(
        litres=litres,
        rate=round(rate, 1),
        hours=round(travelled, 1),
        rate_litres=round(rate_litres, 1),
        fills=len(inside),
        anchor_at=anchor.at,
        last_at=last.at,
    )


def fill_rates(fills: list[Fill], start: datetime, end: datetime, validated_only: bool = True) -> list[tuple[Fill, float, float]]:
    """(fill, rate, hours) for each fill in [start, end) whose previous
    good reading lies behind it."""

    out = []
    previous: Optional[Fill] = None
    for f in fills:
        if f.meter is None:
            continue
        if previous is not None and start <= f.at < end:
            travelled = f.meter - previous.meter
            if travelled > 0 and (not validated_only or f.status in VALIDATED):
                out.append((f, f.litres / travelled, travelled))
        previous = f
    return out


def class_baselines(
    fills_by_unit: dict[int, list[Fill]],
    equipment: dict[int, Equipment],
    end: datetime,
) -> dict[str, dict]:
    """Class median of fill-to-fill L/h over the BASELINE_DAYS before `end`."""

    start = end - timedelta(days=BASELINE_DAYS)
    rates: dict[str, list[float]] = {}
    for unit_id, fills in fills_by_unit.items():
        unit = equipment[unit_id]
        if unit.usage_meter == "km":
            continue
        rates.setdefault(unit.equipment_class, []).extend(r for _f, r, _h in fill_rates(fills, start, end))
    out = {}
    for cls, values in rates.items():
        out[cls] = {
            "value": round(median(values), 1) if len(values) >= MIN_BASELINE_RATES else None,
            "rates": len(values),
            "source": "history",
        }
    return out


def unit_baseline(unit: Equipment, classes: dict[str, dict]) -> tuple[Optional[float], Optional[str]]:
    if unit.baseline_lph is not None and unit.baseline_source in ("manual", "manufacturer"):
        return float(unit.baseline_lph), unit.baseline_source
    cls = classes.get(unit.equipment_class) or {}
    if cls.get("value") is not None:
        return cls["value"], "history"
    if unit.baseline_lph is not None:
        return float(unit.baseline_lph), unit.baseline_source or "history"
    return None, None


def pct_vs(value: Optional[float], baseline: Optional[float]) -> Optional[float]:
    if value is None or not baseline:
        return None
    return round((value - baseline) / baseline * 100, 1)


# ------------------------------------------------------------
# Shifts
# ------------------------------------------------------------

def day_window(db: Session, tenant: dict) -> tuple[time, time]:
    """Day shift start/end from the mine's shift patterns, else 08–20."""

    try:
        rows = db.execute(
            text(
                "SELECT shift_name, shift_type, start_time, end_time FROM shift_patterns "
                "WHERE mine_id = :mine_id AND (is_active IS NULL OR is_active = :yes)"
            ),
            {"mine_id": tenant["mine_id"], "yes": True},
        ).mappings().all()
    except Exception:  # table missing in some test databases
        db.rollback()
        return DEFAULT_DAY_START, DEFAULT_DAY_END
    for row in rows:
        label = f"{row['shift_type'] or ''} {row['shift_name'] or ''}".lower()
        if "day" in label or "өдөр" in label:
            start, end = row["start_time"], row["end_time"]
            if isinstance(start, str):
                start = time.fromisoformat(start)
            if isinstance(end, str):
                end = time.fromisoformat(end)
            return start, end
    return DEFAULT_DAY_START, DEFAULT_DAY_END


def is_day(moment_local: datetime, window: tuple[time, time]) -> bool:
    start, end = window
    t = moment_local.time()
    if start <= end:
        return start <= t < end
    return t >= start or t < end


# ------------------------------------------------------------
# Production tonnes (site level)
# ------------------------------------------------------------

def production_tonnes(db: Session, tenant: dict, first: date, last: date) -> Optional[float]:
    """Ore + waste tonnes from the production report, or None when the
    site has no production rows for those days."""

    try:
        row = db.execute(
            text(
                "SELECT COUNT(*) AS days, "
                "COALESCE(SUM(COALESCE(ore_actual, 0) + COALESCE(waste_actual, 0)), 0) AS tonnes "
                "FROM public.production_daily "
                "WHERE company_id = :company_id AND mine_id = :mine_id "
                "AND report_date >= :first AND report_date <= :last"
            ),
            {"company_id": tenant["company_id"], "mine_id": tenant["mine_id"], "first": first, "last": last},
        ).mappings().first()
    except Exception:
        db.rollback()
        logger.info("No production report table for fuel per tonne")
        return None
    if not row or not row["days"] or not row["tonnes"]:
        return None
    return float(row["tonnes"])


# ------------------------------------------------------------
# Page data
# ------------------------------------------------------------

def active_equipment(db: Session, tenant: dict) -> dict[int, Equipment]:
    rows = (
        db.query(Equipment)
        .filter(Equipment.company_id == tenant["company_id"], Equipment.mine_id == tenant["mine_id"])
        .all()
    )
    return {row.id: row for row in rows}


def _cost(db: Session, tenant: dict, litres_by_day: dict[date, float]) -> tuple[Optional[float], Optional[float]]:
    total = 0.0
    priced = False
    latest_price = None
    for day in sorted(litres_by_day):
        price = price_on(db, tenant, day)
        if price is None:
            continue
        priced = True
        latest_price = float(price.price_per_l)
        total += litres_by_day[day] * latest_price
    return (round(total) if priced else None), latest_price


def consumption(
    db: Session,
    tenant: dict,
    first: date,
    last: date,
    equipment_class: Optional[str] = None,
    open_cases: Optional[dict[int, int]] = None,
) -> dict:
    """Everything board 04 shows for [first, last] (site days)."""

    settings = get_settings(db, tenant)
    zone = site_zone(settings.timezone)
    start = local_day_bounds(first, zone)[0]
    end = local_day_bounds(last, zone)[1]
    days = (last - first).days + 1
    alert_pct = float(settings.lph_alert_pct)

    equipment = active_equipment(db, tenant)
    fills = load_fills(db, tenant, start, end, equipment, lookback_days=max(60, BASELINE_DAYS + 5))
    baselines = class_baselines(fills, equipment, end)
    window = day_window(db, tenant)
    open_cases = open_cases or {}
    # Engine hours over the same span as the meter (the anchor fill is usually within days).
    engine = telematics.load_hours(db, tenant, start - timedelta(days=3), end)

    units = []
    class_counts: dict[str, dict] = {}
    litres_by_day: dict[date, float] = {}
    haul_litres = 0.0
    fleet_litres = fleet_hours = fleet_base = 0.0
    shift_totals = {"day": [0.0, 0.0], "night": [0.0, 0.0]}  # litres, hours

    for unit_id, unit in sorted(equipment.items(), key=lambda item: item[1].code):
        unit_fills = fills.get(unit_id, [])
        period = unit_period(unit_fills, start, end, per_km=unit.usage_meter == "km")
        if period.fills == 0 and not unit.is_active:
            continue
        info = class_counts.setdefault(unit.equipment_class, {"units": 0, "litres": 0.0})
        info["units"] += 1
        info["litres"] += period.litres

        for f in unit_fills:
            if start <= f.at < end:
                day = local_date(f.at, zone)
                litres_by_day[day] = litres_by_day.get(day, 0.0) + f.litres
        if unit.equipment_class == HAUL_CLASS:
            haul_litres += period.litres

        if equipment_class and unit.equipment_class != equipment_class:
            continue

        baseline, source = unit_baseline(unit, baselines)
        vs = pct_vs(period.rate, baseline) if unit.usage_meter != "km" else None
        if period.rate is not None and unit.usage_meter != "km" and period.hours:
            fleet_litres += period.rate_litres
            fleet_hours += period.hours
            if baseline:
                fleet_base += baseline * period.hours
            for f, rate, hours in fill_rates(unit_fills, start, end, validated_only=False):
                key = "day" if is_day(f.at.astimezone(zone), window) else "night"
                shift_totals[key][0] += f.litres
                shift_totals[key][1] += hours

        case = open_cases.get(unit_id)
        flag = "case" if case else ("watch" if vs is not None and vs >= WATCH_PCT else None)
        units.append({
            "equipment_id": unit_id,
            "code": unit.code,
            "equipment_class": unit.equipment_class,
            "usage_meter": unit.usage_meter,
            "fills": period.fills,
            "hours": period.hours,
            "telematics_hours": telematics.between(engine.get(unit_id, []), period.anchor_at, period.last_at)
            if unit.usage_meter != "km" and period.hours else None,
            "litres": round(period.litres, 1),
            "litres_per_day": round(period.litres / days, 1),
            "rate": period.rate,
            "rate_unit": "l_per_100km" if unit.usage_meter == "km" else "l_per_h",
            "baseline": baseline,
            "baseline_source": source,
            "vs_baseline_pct": vs,
            "tonnes": None,
            "litres_per_tonne": None,
            "flag": flag,
            "anomaly_id": case,
            "reason": period.reason if period.rate is None and period.fills else None,
            "reason_since": period.reason_since,
        })

    units.sort(key=lambda u: (u["vs_baseline_pct"] is None, -(u["vs_baseline_pct"] or 0), u["code"]))

    fleet_rate = round(fleet_litres / fleet_hours, 1) if fleet_hours else None
    fleet_baseline = round(fleet_base / fleet_hours, 1) if fleet_hours and fleet_base else None

    tonnes = production_tonnes(db, tenant, first, last)
    haul_lpt = round(haul_litres / tonnes, 3) if tonnes and haul_litres else None
    base_first, base_last = first - timedelta(days=BASELINE_DAYS), first - timedelta(days=1)
    base_tonnes = production_tonnes(db, tenant, base_first, base_last)
    base_haul = 0.0
    if base_tonnes:
        b_start, b_end = local_day_bounds(base_first, zone)[0], start
        for unit_id, unit in equipment.items():
            if unit.equipment_class == HAUL_CLASS:
                base_haul += sum(f.litres for f in fills.get(unit_id, []) if b_start <= f.at < b_end)
    haul_lpt_baseline = round(base_haul / base_tonnes, 3) if base_tonnes and base_haul else None

    cost, price = _cost(db, tenant, litres_by_day)
    cost_per_tonne = round(haul_lpt * price) if haul_lpt and price else None

    def shift_rate(key):
        litres, hours = shift_totals[key]
        return round(litres / hours, 1) if hours else None

    return {
        "from": first,
        "to": last,
        "days": days,
        "equipment_class": equipment_class,
        "alert_pct": alert_pct,
        "watch_pct": WATCH_PCT,
        "kpis": {
            "fleet_lph": fleet_rate,
            "fleet_baseline": fleet_baseline,
            "fleet_vs_pct": pct_vs(fleet_rate, fleet_baseline),
            "haul_lpt": haul_lpt,
            "haul_lpt_baseline": haul_lpt_baseline,
            "tonnes": tonnes,
            "cost_per_tonne": cost_per_tonne,
            "price_per_l": price,
            "litres": round(sum(litres_by_day.values()), 1),
            "cost": cost,
        },
        "classes": [
            {"equipment_class": cls, "units": v["units"], "litres": round(v["litres"], 1)}
            for cls, v in sorted(class_counts.items(), key=lambda item: -item[1]["litres"])
        ],
        "baselines": baselines,
        "units": units,
        "day_night": {
            "day": shift_rate("day"),
            "night": shift_rate("night"),
            "day_start": window[0].strftime("%H:%M"),
            "day_end": window[1].strftime("%H:%M"),
        },
        "sources": {
            "tonnes": "production_report" if tonnes else None,
            "per_machine_tonnes": None,
        },
    }


def daily_rates(
    fills: list[Fill],
    days: Iterable[date],
    zone,
    per_km: bool = False,
) -> list[dict]:
    """Daily L/h for one unit (used by the L/h anomaly rule and its chart)."""

    out = []
    for day in days:
        start, end = local_day_bounds(day, zone)
        period = unit_period(fills, start, end, per_km=per_km)
        out.append({"date": day, "rate": period.rate, "hours": period.hours, "litres": round(period.litres, 1)})
    return out
