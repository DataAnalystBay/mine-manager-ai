"""Tank dip readings (board M4). Inventory is stored apart from
dispensing and is never derived from it."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.fuel import FuelTankDip
from app.schemas.fuel import DipCreate
from app.services.fuel.calibration import CalibrationError, dip_to_litres
from app.services.fuel.common import as_utc, site_zone, user_name
from app.services.fuel.setup_service import (
    current_chart,
    get_settings,
    get_tank,
    last_dip,
    serialize_dip,
)


def _calibration_error(exc: CalibrationError) -> HTTPException:
    return HTTPException(
        status_code=422,
        detail={"code": exc.code, "message": str(exc)},
    )


def preview_dip(db: Session, tenant: dict, tank_id: int, dip_cm: float) -> dict:
    tank = get_tank(db, tenant, tank_id)
    chart = current_chart(db, tenant, tank.id)
    if chart is None:
        raise _calibration_error(
            CalibrationError("chart_missing", "Upload a calibration chart for this tank first")
        )

    try:
        litres = dip_to_litres(chart.points, dip_cm)
    except CalibrationError as exc:
        raise _calibration_error(exc) from exc

    previous = last_dip(db, tenant, tank.id)
    return {
        "tank_id": tank.id,
        "dip_cm": float(dip_cm),
        "litres": litres,
        "calibration_version": chart.version,
        "previous": serialize_dip(previous, tank.code) if previous else None,
    }


def record_dip(db: Session, tenant: dict, data: DipCreate, user, now: datetime) -> FuelTankDip:
    tank = get_tank(db, tenant, data.tank_id)
    if not tank.is_active:
        raise HTTPException(
            status_code=422,
            detail={"code": "tank_inactive", "message": "This tank is not active"},
        )

    chart = current_chart(db, tenant, tank.id)
    litres: Optional[float] = None
    version: Optional[int] = None

    if data.dip_cm is not None:
        if chart is None:
            raise _calibration_error(
                CalibrationError("chart_missing", "Upload a calibration chart for this tank first")
            )
        try:
            litres = dip_to_litres(chart.points, data.dip_cm)
        except CalibrationError as exc:
            raise _calibration_error(exc) from exc
        version = chart.version
    elif data.litres is not None:
        # Gauge or sight-glass reading already in litres.
        litres = data.litres
    else:
        raise HTTPException(
            status_code=422,
            detail={"code": "dip_value_required", "message": "Enter the dip in cm or the litres"},
        )

    if litres > float(tank.capacity_l) * 1.02:
        raise HTTPException(
            status_code=422,
            detail={"code": "dip_over_capacity", "message": "The reading is more than the tank holds"},
        )

    zone = site_zone(get_settings(db, tenant).timezone)
    measured_at = as_utc(data.measured_at, zone) if data.measured_at else now

    row = FuelTankDip(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        tank_id=tank.id,
        measured_at=measured_at,
        dip_cm=data.dip_cm,
        litres=litres,
        calibration_version=version,
        water_found=data.water_found,
        measured_by_user_id=getattr(user, "id", None),
        measured_by_name=user_name(user),
        source=data.source,
        note=data.note or None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_dips(db: Session, tenant: dict, tank_id: Optional[int] = None, limit: int = 50) -> list[dict]:
    query = db.query(FuelTankDip).filter(
        FuelTankDip.company_id == tenant["company_id"],
        FuelTankDip.mine_id == tenant["mine_id"],
        FuelTankDip.is_void.is_(False),
    )
    if tank_id:
        query = query.filter(FuelTankDip.tank_id == tank_id)

    rows = query.order_by(FuelTankDip.measured_at.desc(), FuelTankDip.id.desc()).limit(limit).all()
    codes = {}
    for row in rows:
        if row.tank_id not in codes:
            codes[row.tank_id] = get_tank(db, tenant, row.tank_id).code
    return [serialize_dip(r, codes.get(r.tank_id)) for r in rows]
