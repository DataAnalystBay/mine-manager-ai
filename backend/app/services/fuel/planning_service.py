"""
Fuel planning and forecast (Target Design board 09).

    daily need     = litres each class dispensed per day over the last 14
                     full days (or since the first fill, if the site is newer);
                     haul trucks are scaled by the production plan when it
                     has tonnes for the rest of the month
    month-end      = actual month to date + remaining days × daily need,
                     with an 80% band of ±1.28 σ √(remaining days)
    safety date    = day book stock reaches the site's safety level
    order by       = safety date − supplier lead days − 1 day buffer

Every number is an estimate and the page says what it was built from.
"""

from __future__ import annotations

import calendar
import logging
import math
from datetime import date, datetime, timedelta
from statistics import pstdev
from typing import Optional

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.models.fuel import FuelTransaction
from app.services.fuel import consumption, plan_service, reconciliation
from app.services.fuel.common import as_utc, local_date, local_day_bounds, site_zone
from app.services.fuel.setup_service import get_settings, price_on

logger = logging.getLogger(__name__)

HISTORY_DAYS = 14
BAND_Z = 1.28          # 80% band
SCALE_LIMITS = (0.5, 1.5)
WHAT_IF_DISTANCE_PCT = 10
WHAT_IF_PRICE_PCT = 5


def _num(value) -> Optional[float]:
    return float(value) if value is not None else None


def _production(db: Session, tenant: dict, first: date, last: date) -> dict[date, dict]:
    """Plan and actual tonnes (ore + waste) per day from the production report."""

    try:
        rows = db.execute(
            text(
                "SELECT report_date, ore_plan, waste_plan, ore_actual, waste_actual FROM public.production_daily "
                "WHERE company_id = :company_id AND mine_id = :mine_id AND report_date >= :first AND report_date <= :last"
            ),
            {"company_id": tenant["company_id"], "mine_id": tenant["mine_id"], "first": first, "last": last},
        ).mappings().all()
    except Exception:
        db.rollback()
        return {}
    out = {}
    for row in rows:
        day = row["report_date"]
        if isinstance(day, str):
            day = date.fromisoformat(day[:10])
        elif isinstance(day, datetime):
            day = day.date()
        out[day] = {
            "plan": (float(row["ore_plan"] or 0) + float(row["waste_plan"] or 0)) or None,
            "actual": (float(row["ore_actual"] or 0) + float(row["waste_actual"] or 0)) or None,
        }
    return out


def haul_scale(db: Session, tenant: dict, today: date, last: date, hist: list[date]) -> Optional[float]:
    """Planned tonnes per day for the rest of the month ÷ actual tonnes per
    day over the history window, clamped to a sane range; None when the
    production report can't say."""

    if today > last or not hist:
        return None
    rows = _production(db, tenant, hist[0], last)
    planned = [rows[d]["plan"] for d in rows if today <= d <= last and rows[d]["plan"]]
    actual = [rows[d]["actual"] for d in rows if hist[0] <= d <= hist[-1] and rows[d]["actual"]]
    if not planned or not actual:
        return None
    factor = (sum(planned) / len(planned)) / (sum(actual) / len(actual))
    return round(min(max(factor, SCALE_LIMITS[0]), SCALE_LIMITS[1]), 3)


def planning(db: Session, tenant: dict, now: datetime, month: Optional[date] = None) -> dict:
    settings = get_settings(db, tenant)
    zone = site_zone(settings.timezone)
    today = local_date(now, zone)
    first = (month or today).replace(day=1)
    days_in_month = calendar.monthrange(first.year, first.month)[1]
    last = first.replace(day=days_in_month)
    equipment = consumption.active_equipment(db, tenant)
    classes = {unit_id: unit.equipment_class for unit_id, unit in equipment.items()}

    # History window: the 14 full days before today, from the first fill on.
    first_fill = (
        db.query(func.min(FuelTransaction.occurred_at))
        .filter(
            FuelTransaction.company_id == tenant["company_id"],
            FuelTransaction.mine_id == tenant["mine_id"],
            FuelTransaction.txn_type == "fill",
            FuelTransaction.status != "void",
        )
        .scalar()
    )
    first_fill_day = local_date(as_utc(first_fill), zone) if first_fill else None
    hist_start = today - timedelta(days=HISTORY_DAYS)
    if first_fill_day and first_fill_day > hist_start:
        hist_start = first_fill_day
    hist = [hist_start + timedelta(days=i) for i in range((today - hist_start).days)] if first_fill_day else []

    query_start = min(first, hist_start) if hist else first
    start = local_day_bounds(query_start, zone)[0]
    end = local_day_bounds(max(last, today), zone)[1]
    by_day_class: dict[date, dict[str, float]] = {}
    for row in db.query(FuelTransaction).filter(
        FuelTransaction.company_id == tenant["company_id"],
        FuelTransaction.mine_id == tenant["mine_id"],
        FuelTransaction.txn_type == "fill",
        FuelTransaction.status != "void",
        FuelTransaction.occurred_at >= start,
        FuelTransaction.occurred_at < end,
    ):
        day = local_date(as_utc(row.occurred_at), zone)
        cls = classes.get(row.equipment_id, "other")
        by_day_class.setdefault(day, {})
        by_day_class[day][cls] = by_day_class[day].get(cls, 0.0) + float(row.litres)

    # Daily need per class ------------------------------------------
    daily_class: dict[str, float] = {}
    if hist:
        for day in hist:
            for cls, litres in by_day_class.get(day, {}).items():
                daily_class[cls] = daily_class.get(cls, 0.0) + litres
        daily_class = {cls: value / len(hist) for cls, value in daily_class.items()}
    scale = haul_scale(db, tenant, today, last, hist) if first <= today <= last else None
    if scale and "haul_truck" in daily_class:
        daily_class["haul_truck"] *= scale
    daily_need = round(sum(daily_class.values()), 1)
    totals = [sum(by_day_class.get(day, {}).values()) for day in hist]
    sigma = pstdev(totals) if len(totals) >= 2 else 0.0

    # Month: actual, forecast, plan ----------------------------------
    actual_by_day = {d: round(sum(v.values()), 1) for d, v in by_day_class.items() if first <= d <= last}
    actual = round(sum(v for d, v in actual_by_day.items() if d <= today), 1)
    if today < first:
        remaining = days_in_month
    elif today > last:
        remaining = 0
    else:
        remaining = (last - today).days
    forecast = round(actual + daily_need * remaining, 1)
    band = round(BAND_Z * sigma * math.sqrt(remaining), 1) if remaining else 0.0
    plan_row = plan_service.get_plan(db, tenant, first)
    plan_litres = _num(plan_row.litres) if plan_row else None
    price_row = price_on(db, tenant, min(today, last) if today >= first else first)
    price = _num(price_row.price_per_l) if price_row else None

    series = []
    running = 0.0
    for offset in range(days_in_month):
        day = first + timedelta(days=offset)
        point = {"date": day, "plan": round(plan_litres / days_in_month * (offset + 1), 1) if plan_litres else None}
        if day <= today:
            running += actual_by_day.get(day, 0.0)
            point["actual"] = round(running, 1)
        if day >= today and remaining:
            ahead = (day - today).days
            mid = actual + daily_need * ahead
            spread = BAND_Z * sigma * math.sqrt(ahead)
            point.update(forecast=round(mid, 1), low=round(max(actual, mid - spread), 1), high=round(mid + spread, 1))
        series.append(point)

    # Stock and reorder --------------------------------------------
    summary = reconciliation.site_summary(db, tenant, now)
    book = summary.get("book_litres")
    safety = _num(settings.safety_stock_l)
    lead = int(settings.supplier_lead_days if settings.supplier_lead_days is not None else 2)
    order_size = _num(settings.order_size_l) or 18000.0
    reorder = {
        "safety_stock_l": safety,
        "lead_days": lead,
        "order_size_l": order_size,
        "supplier": settings.default_supplier,
        "safety_date": None,
        "order_by": None,
        "delivery_by": None,
        "urgent": False,
        "status": "no_safety_level" if not safety else ("no_stock" if book is None else ("no_use" if not daily_need else "ok")),
    }
    days_of_cover = round(book / daily_need, 1) if book is not None and daily_need else None
    if reorder["status"] == "ok":
        days_left = max(0.0, (book - safety) / daily_need)
        safety_date = today + timedelta(days=math.floor(days_left))
        order_by = safety_date - timedelta(days=lead + 1)
        urgent = order_by <= today
        order_by = max(order_by, today)
        reorder.update(
            safety_date=safety_date,
            order_by=order_by,
            delivery_by=order_by + timedelta(days=lead),
            urgent=urgent,
        )

    # What-if (estimates) -------------------------------------------
    month_need = daily_need * 30
    haul_month = daily_class.get("haul_truck", 0.0) * 30
    units = []
    cons = consumption.consumption(db, tenant, hist[0], hist[-1]) if hist else None
    if cons:
        for unit in cons["units"]:
            if unit["rate"] and unit["baseline"] and unit["hours"] and unit["rate"] > unit["baseline"]:
                litres = (unit["rate"] - unit["baseline"]) * (unit["hours"] / len(hist)) * 30
                units.append({"equipment_id": unit["equipment_id"], "code": unit["code"], "litres_month": round(litres),
                              "cost_month": round(litres * price) if price else None})
        units.sort(key=lambda u: -u["litres_month"])
    what_if = {
        "distance_pct": WHAT_IF_DISTANCE_PCT,
        "distance_litres_month": round(haul_month * WHAT_IF_DISTANCE_PCT / 100),
        "haul_litres_month": round(haul_month),
        "price_pct": WHAT_IF_PRICE_PCT,
        "price_cost_month": round(month_need * price * WHAT_IF_PRICE_PCT / 100) if price else None,
        "month_cost": round(month_need * price) if price else None,
        "units": units[:5],
    }

    # Next 4 weeks by class -----------------------------------------
    weeks = []
    for week in range(4):
        start_day = today + timedelta(days=1 + week * 7)
        weeks.append({"from": start_day, "to": start_day + timedelta(days=6)})
    demand = [
        {"equipment_class": cls, "weeks": [round(daily * 7) for _ in weeks]}
        for cls, daily in sorted(daily_class.items(), key=lambda item: -item[1])
    ]

    return {
        "month": first.isoformat()[:7],
        "today": today,
        "history_days": len(hist),
        "method": "production_plan" if scale else ("history" if hist else "none"),
        "haul_scale": scale,
        "daily_need": daily_need,
        "daily_by_class": {cls: round(v, 1) for cls, v in daily_class.items()},
        "plan_litres": plan_litres,
        "plan_cost": round(plan_litres * price) if plan_litres and price else None,
        "actual": actual,
        "forecast": forecast,
        "forecast_low": round(max(actual, forecast - band), 1),
        "forecast_high": round(forecast + band, 1),
        "forecast_cost": round(forecast * price) if price else None,
        "vs_plan_pct": round((forecast - plan_litres) / plan_litres * 100, 1) if plan_litres else None,
        "remaining_days": remaining,
        "price_per_l": price,
        "series": series,
        "stock": {
            "book_litres": book,
            "measured_litres": summary.get("measured_litres"),
            "days_of_cover": days_of_cover,
        },
        "reorder": reorder,
        "what_if": what_if,
        "weeks": weeks,
        "demand": demand,
    }
