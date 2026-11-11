"""
Tank reconciliation (Target Design board 03), dip to dip.

For each pair of consecutive dips on a tank:

    expected = opening dip + deliveries − fills − transfers out + transfers in
    variance = closing dip − expected

A period is within tolerance when |variance| / expected is at most the
site's stock tolerance (decision D1: % of expected stock).

Nothing is stored: periods are computed from dips and movements each
time, so corrections and voids always flow through. Void records are
ignored. Wording stays neutral — a variance is something to check,
never an accusation.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.fuel import FuelTank, FuelTankDip, FuelTransaction
from app.services.fuel.common import as_utc, local_date, local_day_bounds, site_zone
from app.services.fuel.setup_service import get_settings, list_tanks

ZERO = Decimal("0")


# ------------------------------------------------------------
# Pure maths
# ------------------------------------------------------------

@dataclass(frozen=True)
class Movements:
    fills: Decimal = ZERO
    receipts: Decimal = ZERO
    transfers_out: Decimal = ZERO
    transfers_in: Decimal = ZERO


def reconcile(opening: Decimal, closing: Decimal, moves: Movements, tolerance_pct: Decimal) -> dict:
    opening = Decimal(opening)
    closing = Decimal(closing)
    expected = opening + moves.receipts - moves.fills - moves.transfers_out + moves.transfers_in
    variance = closing - expected
    if expected > 0:
        pct = (variance / expected * 100).quantize(Decimal("0.01"))
        within = abs(pct) <= Decimal(tolerance_pct)
    else:
        pct = None
        within = abs(variance) < 1
    return {
        "opening": float(opening),
        "receipts": float(moves.receipts),
        "fills": float(moves.fills),
        "transfers_out": float(moves.transfers_out),
        "transfers_in": float(moves.transfers_in),
        "expected": float(expected.quantize(Decimal("0.1"))),
        "measured": float(closing),
        "variance": float(variance.quantize(Decimal("0.1"))),
        "variance_pct": float(pct) if pct is not None else None,
        "within_tolerance": bool(within),
    }


# ------------------------------------------------------------
# Database helpers
# ------------------------------------------------------------

def _dips(db: Session, tenant: dict, tank_id: int):
    return db.query(FuelTankDip).filter(
        FuelTankDip.company_id == tenant["company_id"],
        FuelTankDip.mine_id == tenant["mine_id"],
        FuelTankDip.tank_id == tank_id,
        FuelTankDip.is_void.is_(False),
    )


def movements_between(
    db: Session,
    tenant: dict,
    tank_id: int,
    start: Optional[datetime],
    end: datetime,
) -> Movements:
    """Movements after `start` (exclusive) up to `end` (inclusive)."""

    def total(kind: str, column) -> Decimal:
        query = db.query(func.coalesce(func.sum(FuelTransaction.litres), 0)).filter(
            FuelTransaction.company_id == tenant["company_id"],
            FuelTransaction.mine_id == tenant["mine_id"],
            FuelTransaction.status != "void",
            FuelTransaction.txn_type == kind,
            column == tank_id,
            FuelTransaction.occurred_at <= end,
        )
        if start is not None:
            query = query.filter(FuelTransaction.occurred_at > start)
        return Decimal(str(query.scalar() or 0))

    return Movements(
        fills=total("fill", FuelTransaction.tank_id),
        receipts=total("delivery", FuelTransaction.tank_id),
        transfers_out=total("transfer", FuelTransaction.tank_id),
        transfers_in=total("transfer", FuelTransaction.dest_tank_id),
    )


def _period(db: Session, tenant: dict, tank_id: int, opening: FuelTankDip, closing: FuelTankDip, tolerance) -> dict:
    moves = movements_between(db, tenant, tank_id, as_utc(opening.measured_at), as_utc(closing.measured_at))
    result = reconcile(Decimal(opening.litres), Decimal(closing.litres), moves, tolerance)
    result.update({
        "tank_id": tank_id,
        "opening_at": as_utc(opening.measured_at),
        "closing_at": as_utc(closing.measured_at),
        "closing_dip_id": closing.id,
        "measured_by_name": closing.measured_by_name,
        "dip_cm": float(closing.dip_cm) if closing.dip_cm is not None else None,
        "calibration_version": closing.calibration_version,
    })
    return result


def _previous_dip(db: Session, tenant: dict, tank_id: int, dip: FuelTankDip) -> Optional[FuelTankDip]:
    return (
        _dips(db, tenant, tank_id)
        .filter(
            (FuelTankDip.measured_at < dip.measured_at)
            | ((FuelTankDip.measured_at == dip.measured_at) & (FuelTankDip.id < dip.id))
        )
        .order_by(FuelTankDip.measured_at.desc(), FuelTankDip.id.desc())
        .first()
    )


def daily_reconciliation(db: Session, tenant: dict, tank_id: int, day: date) -> Optional[dict]:
    """The period that ends with the first dip of `day` (site time).

    A tank's very first dip has nothing before it, so on that day the
    period closes at the next dip of the day instead.
    """

    settings = get_settings(db, tenant)
    zone = site_zone(settings.timezone)
    start, end = local_day_bounds(day, zone)

    day_dips = (
        _dips(db, tenant, tank_id)
        .filter(FuelTankDip.measured_at >= start, FuelTankDip.measured_at < end)
        .order_by(FuelTankDip.measured_at.asc(), FuelTankDip.id.asc())
        .all()
    )
    for closing in day_dips:
        opening = _previous_dip(db, tenant, tank_id, closing)
        if opening is None:
            continue
        result = _period(db, tenant, tank_id, opening, closing, settings.stock_tolerance_pct)
        result["date"] = day
        result["tolerance_pct"] = float(settings.stock_tolerance_pct)
        return result
    return None


def _day_has_dip(db: Session, tenant: dict, tank_id: int, day: date, zone) -> bool:
    start, end = local_day_bounds(day, zone)
    return (
        _dips(db, tenant, tank_id)
        .filter(FuelTankDip.measured_at >= start, FuelTankDip.measured_at < end)
        .first()
        is not None
    )


def history(db: Session, tenant: dict, tank_id: int, days: int, now: datetime) -> list[dict]:
    """One entry per day, newest first. A day with no period is marked
    missing; `first_dip` tells a tank's first dip apart from no dip."""

    zone = site_zone(get_settings(db, tenant).timezone)
    today = local_date(now, zone)
    out = []
    for offset in range(days):
        day = today - timedelta(days=offset)
        entry = daily_reconciliation(db, tenant, tank_id, day)
        if entry is None:
            entry = {
                "date": day,
                "tank_id": tank_id,
                "missing": True,
                "first_dip": _day_has_dip(db, tenant, tank_id, day, zone),
            }
        out.append(entry)
    return out


def book_stock(db: Session, tenant: dict, tank_id: int, now: datetime) -> Optional[dict]:
    """Last dip plus every movement since: the stock the records say is there."""

    last = _dips(db, tenant, tank_id).order_by(FuelTankDip.measured_at.desc(), FuelTankDip.id.desc()).first()
    if last is None:
        return None
    moves = movements_between(db, tenant, tank_id, as_utc(last.measured_at), now)
    book = Decimal(last.litres) + moves.receipts - moves.fills - moves.transfers_out + moves.transfers_in
    return {
        "last_dip_litres": float(last.litres),
        "last_dip_at": as_utc(last.measured_at),
        "book_litres": float(book.quantize(Decimal("0.1"))),
        "dispensed_since_dip": float(moves.fills),
    }


def latest_period(db: Session, tenant: dict, tank_id: int) -> Optional[dict]:
    dips = (
        _dips(db, tenant, tank_id)
        .order_by(FuelTankDip.measured_at.desc(), FuelTankDip.id.desc())
        .limit(2)
        .all()
    )
    if len(dips) < 2:
        return None
    settings = get_settings(db, tenant)
    return _period(db, tenant, tank_id, dips[1], dips[0], settings.stock_tolerance_pct)


def tank_overview(db: Session, tenant: dict, tank: FuelTank, now: datetime) -> dict:
    stock = book_stock(db, tenant, tank.id, now)
    period = latest_period(db, tenant, tank.id)
    capacity = float(tank.capacity_l)
    measured = stock["last_dip_litres"] if stock else None
    return {
        "tank_id": tank.id,
        "code": tank.code,
        "name": tank.name,
        "kind": tank.kind,
        "capacity_l": capacity,
        "measured_litres": measured,
        "measured_at": stock["last_dip_at"] if stock else None,
        "book_litres": stock["book_litres"] if stock else None,
        "fill_pct": round(measured / capacity * 100, 1) if measured is not None and capacity else None,
        "latest_period": period,
    }


def site_summary(db: Session, tenant: dict, now: datetime) -> dict:
    settings = get_settings(db, tenant)
    zone = site_zone(settings.timezone)
    today = local_date(now, zone)

    tanks = [tank_overview(db, tenant, tank, now) for tank in list_tanks(db, tenant, active_only=True)]

    measured = [t["measured_litres"] for t in tanks if t["measured_litres"] is not None]
    book = [t["book_litres"] for t in tanks if t["book_litres"] is not None]

    # Average fuel dispensed per day over the last 7 full days.
    week_start = local_day_bounds(today - timedelta(days=7), zone)[0]
    week_end = local_day_bounds(today, zone)[0]
    week_fills = db.query(func.coalesce(func.sum(FuelTransaction.litres), 0)).filter(
        FuelTransaction.company_id == tenant["company_id"],
        FuelTransaction.mine_id == tenant["mine_id"],
        FuelTransaction.status != "void",
        FuelTransaction.txn_type == "fill",
        FuelTransaction.occurred_at >= week_start,
        FuelTransaction.occurred_at < week_end,
    ).scalar()
    daily_avg = float(week_fills or 0) / 7
    days_of_cover = round(sum(book) / daily_avg, 1) if book and daily_avg > 0 else None

    checked = 0
    within = 0
    for tank in tanks:
        entry = daily_reconciliation(db, tenant, tank["tank_id"], today)
        if entry is not None:
            checked += 1
            within += 1 if entry["within_tolerance"] else 0

    last_delivery = (
        db.query(FuelTransaction)
        .filter(
            FuelTransaction.company_id == tenant["company_id"],
            FuelTransaction.mine_id == tenant["mine_id"],
            FuelTransaction.status != "void",
            FuelTransaction.txn_type == "delivery",
        )
        .order_by(FuelTransaction.occurred_at.desc(), FuelTransaction.id.desc())
        .first()
    )

    return {
        "measured_litres": round(sum(measured), 1) if measured else None,
        "book_litres": round(sum(book), 1) if book else None,
        "daily_avg_dispensed": round(daily_avg, 1) if daily_avg else None,
        "days_of_cover": days_of_cover,
        "tanks_checked_today": checked,
        "tanks_within_today": within,
        "tanks_total": len(tanks),
        "tolerance_pct": float(settings.stock_tolerance_pct),
        "last_delivery": (
            {
                "at": as_utc(last_delivery.occurred_at),
                "litres": float(last_delivery.litres),
                "supplier": last_delivery.supplier,
            }
            if last_delivery
            else None
        ),
        "tanks": tanks,
    }
