"""Fuel setup: tanks, calibration charts, prices, rules (board 08)
and the first-day checklist (board 10)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.dependencies import ROLE_FUEL_ATTENDANT, normalize_role
from app.models.equipment import Equipment
from app.models.fuel import (
    FuelPrice,
    FuelSettings,
    FuelTank,
    FuelTankCalibration,
    FuelTankDip,
    FuelTransaction,
)
from app.models.user import User
from app.schemas.fuel import (
    PriceCreate,
    SettingsUpdate,
    TankCreate,
    TankUpdate,
)
from app.services.fuel.common import (
    as_utc,
    local_date,
    local_day_bounds,
    num,
    site_zone,
    user_name,
)


BASELINE_DAYS_REQUIRED = 14

SETTINGS_DEFAULTS = {
    "stock_tolerance_pct": Decimal("0.5"),
    "lph_alert_pct": Decimal("15"),
    "lph_alert_days": 3,
    "duplicate_window_min": 10,
    "late_entry_hours": 24,
    "savings_min_days_after": 7,
    "operator_pin_required": False,
    "timezone": "Asia/Ulaanbaatar",
    "delivery_tolerance_pct": Decimal("0.5"),
    "supplier_lead_days": 2,
    "order_size_l": Decimal("18000"),
}


def _scoped(db: Session, model, tenant: dict):
    return db.query(model).filter(
        model.company_id == tenant["company_id"],
        model.mine_id == tenant["mine_id"],
    )


# ------------------------------------------------------------
# Settings
# ------------------------------------------------------------

def get_settings(db: Session, tenant: dict) -> FuelSettings:
    """Stored settings, or unsaved defaults when none exist yet."""

    row = _scoped(db, FuelSettings, tenant).first()
    if row is not None:
        return row

    return FuelSettings(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        **SETTINGS_DEFAULTS,
    )


# Optional settings an admin may empty again; the rest keep their value.
CLEARABLE_SETTINGS = {"safety_stock_l", "default_supplier"}


def update_settings(db: Session, tenant: dict, data: SettingsUpdate) -> FuelSettings:
    row = _scoped(db, FuelSettings, tenant).first()
    if row is None:
        row = FuelSettings(
            company_id=tenant["company_id"],
            mine_id=tenant["mine_id"],
            **SETTINGS_DEFAULTS,
        )
        db.add(row)

    for key, value in data.model_dump(exclude_unset=True).items():
        if value is not None or key in CLEARABLE_SETTINGS:
            setattr(row, key, value)

    db.commit()
    db.refresh(row)
    return row


# ------------------------------------------------------------
# Tanks and calibration charts
# ------------------------------------------------------------

def get_tank(db: Session, tenant: dict, tank_id: int) -> FuelTank:
    row = _scoped(db, FuelTank, tenant).filter(FuelTank.id == tank_id).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fuel tank not found",
        )
    return row


def current_chart(db: Session, tenant: dict, tank_id: int) -> Optional[FuelTankCalibration]:
    return (
        _scoped(db, FuelTankCalibration, tenant)
        .filter(
            FuelTankCalibration.tank_id == tank_id,
            FuelTankCalibration.is_current.is_(True),
        )
        .order_by(FuelTankCalibration.version.desc())
        .first()
    )


def last_dip(db: Session, tenant: dict, tank_id: int) -> Optional[FuelTankDip]:
    return (
        _scoped(db, FuelTankDip, tenant)
        .filter(FuelTankDip.tank_id == tank_id, FuelTankDip.is_void.is_(False))
        .order_by(FuelTankDip.measured_at.desc(), FuelTankDip.id.desc())
        .first()
    )


def serialize_dip(dip: FuelTankDip, tank_code: Optional[str] = None) -> dict:
    return {
        "id": dip.id,
        "tank_id": dip.tank_id,
        "tank_code": tank_code,
        "measured_at": dip.measured_at,
        "dip_cm": num(dip.dip_cm),
        "litres": num(dip.litres),
        "calibration_version": dip.calibration_version,
        "water_found": bool(dip.water_found),
        "measured_by_name": dip.measured_by_name,
        "source": dip.source,
    }


def serialize_tank(db: Session, tenant: dict, tank: FuelTank) -> dict:
    chart = current_chart(db, tenant, tank.id)
    dip = last_dip(db, tenant, tank.id)
    points = chart.points if chart else []
    return {
        "id": tank.id,
        "code": tank.code,
        "name": tank.name,
        "kind": tank.kind,
        "capacity_l": num(tank.capacity_l),
        "is_active": bool(tank.is_active),
        "chart_version": chart.version if chart else None,
        "chart_points": len(points),
        "chart_range_cm": [points[0][0], points[-1][0]] if points else None,
        "last_dip": serialize_dip(dip, tank.code) if dip else None,
    }


def list_tanks(db: Session, tenant: dict, active_only: bool = False) -> list[FuelTank]:
    query = _scoped(db, FuelTank, tenant)
    if active_only:
        query = query.filter(FuelTank.is_active.is_(True))
    return query.order_by(FuelTank.code.asc()).all()


def create_tank(db: Session, tenant: dict, data: TankCreate) -> FuelTank:
    exists = _scoped(db, FuelTank, tenant).filter(FuelTank.code == data.code).first()
    if exists is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Tank '{data.code}' already exists at this site",
        )

    row = FuelTank(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        is_active=True,
        **data.model_dump(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_tank(db: Session, tenant: dict, tank_id: int, data: TankUpdate) -> FuelTank:
    row = get_tank(db, tenant, tank_id)
    for key, value in data.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return row


def upload_chart(
    db: Session,
    tenant: dict,
    tank_id: int,
    points: list[list[float]],
    user,
) -> FuelTankCalibration:
    tank = get_tank(db, tenant, tank_id)

    latest = (
        _scoped(db, FuelTankCalibration, tenant)
        .filter(FuelTankCalibration.tank_id == tank.id)
        .order_by(FuelTankCalibration.version.desc())
        .first()
    )

    _scoped(db, FuelTankCalibration, tenant).filter(
        FuelTankCalibration.tank_id == tank.id,
    ).update({FuelTankCalibration.is_current: False}, synchronize_session=False)

    chart = FuelTankCalibration(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        tank_id=tank.id,
        version=(latest.version + 1) if latest else 1,
        points=points,
        is_current=True,
        uploaded_by_user_id=getattr(user, "id", None),
        uploaded_by_name=user_name(user),
    )
    db.add(chart)
    db.commit()
    db.refresh(chart)
    return chart


# ------------------------------------------------------------
# Prices
# ------------------------------------------------------------

def list_prices(db: Session, tenant: dict, fuel_type: str = "diesel") -> list[FuelPrice]:
    return (
        _scoped(db, FuelPrice, tenant)
        .filter(FuelPrice.fuel_type == fuel_type)
        .order_by(FuelPrice.effective_from.desc())
        .all()
    )


def create_price(db: Session, tenant: dict, data: PriceCreate, user) -> FuelPrice:
    exists = (
        _scoped(db, FuelPrice, tenant)
        .filter(
            FuelPrice.fuel_type == data.fuel_type,
            FuelPrice.effective_from == data.effective_from,
        )
        .first()
    )
    if exists is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A price already starts on that date",
        )

    row = FuelPrice(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        fuel_type=data.fuel_type,
        price_per_l=data.price_per_l,
        effective_from=data.effective_from,
        created_by_user_id=getattr(user, "id", None),
        created_by_name=user_name(user),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def price_on(
    db: Session,
    tenant: dict,
    day: date,
    fuel_type: str = "diesel",
) -> Optional[FuelPrice]:
    return (
        _scoped(db, FuelPrice, tenant)
        .filter(
            FuelPrice.fuel_type == fuel_type,
            FuelPrice.effective_from <= day,
        )
        .order_by(FuelPrice.effective_from.desc())
        .first()
    )


# ------------------------------------------------------------
# First-day checklist (board 10)
# ------------------------------------------------------------

def setup_progress(
    db: Session,
    tenant: dict,
    auth_company_id: Optional[int],
    now: datetime,
) -> dict:
    settings = get_settings(db, tenant)
    zone = site_zone(settings.timezone)

    tanks = list_tanks(db, tenant, active_only=True)
    tank_ids = [t.id for t in tanks]

    charted = 0
    dipped = 0
    for tank in tanks:
        if current_chart(db, tenant, tank.id) is not None:
            charted += 1
        if last_dip(db, tenant, tank.id) is not None:
            dipped += 1

    equipment_count = (
        _scoped(db, Equipment, tenant)
        .filter(Equipment.is_active.is_(True))
        .count()
    )

    has_price = _scoped(db, FuelPrice, tenant).count() > 0

    attendants = 0
    if auth_company_id is not None:
        for user in db.query(User).filter(User.company_id == auth_company_id).all():
            if normalize_role(user.role) == ROLE_FUEL_ATTENDANT and user.is_active:
                attendants += 1

    fills_query = _scoped(db, FuelTransaction, tenant).filter(
        FuelTransaction.txn_type == "fill",
        FuelTransaction.status != "void",
    )
    fills = fills_query.all()

    days = sorted({local_date(f.occurred_at, zone) for f in fills})
    litres_total = sum((Decimal(f.litres) for f in fills), Decimal("0"))
    needs_review = sum(1 for f in fills if f.status == "needs_review")
    passing_pct = (
        round((len(fills) - needs_review) / len(fills) * 100, 1)
        if fills
        else None
    )

    today = local_date(now, zone)
    daily = []
    for offset in range(BASELINE_DAYS_REQUIRED - 1, -1, -1):
        day = today - timedelta(days=offset)
        start, end = local_day_bounds(day, zone)
        day_litres = [
            Decimal(f.litres)
            for f in fills
            if start <= as_utc(f.occurred_at) < end
        ]
        daily.append({
            "date": day,
            "litres": float(sum(day_litres)) if day_litres else None,
        })

    steps = [
        {
            "key": "tanks_and_charts",
            "done": bool(tanks) and charted == len(tanks),
            "count": charted,
            "total": len(tanks),
        },
        {
            "key": "equipment",
            "done": equipment_count > 0,
            "count": equipment_count,
        },
        {
            "key": "price",
            "done": has_price,
            "count": 1 if has_price else 0,
        },
        {
            "key": "attendants",
            "done": attendants > 0,
            "count": attendants,
        },
        {
            # Importing past fills sets the baseline in one go (board 07).
            "key": "history_import",
            "done": len(days) >= BASELINE_DAYS_REQUIRED,
            "count": len(days),
            "total": BASELINE_DAYS_REQUIRED,
            "available": True,
        },
        {
            "key": "first_dips",
            "done": bool(tank_ids) and dipped == len(tank_ids),
            "count": dipped,
            "total": len(tank_ids),
        },
    ]

    return {
        "steps": steps,
        "steps_done": sum(1 for s in steps if s["done"]),
        "steps_total": len(steps),
        "baseline_days_collected": min(len(days), BASELINE_DAYS_REQUIRED),
        "baseline_days_required": BASELINE_DAYS_REQUIRED,
        "first_fill_date": days[0] if days else None,
        "fills": len(fills),
        "litres": float(litres_total),
        "fills_passing_pct": passing_pct,
        "needs_review": needs_review,
        "daily": daily,
    }
