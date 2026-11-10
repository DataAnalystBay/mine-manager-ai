"""
Deliveries (boards 03 and M5) and tank transfers.

Received litres come from the tank dips before and after the delivery,
never from the invoice. A difference beyond the site's delivery
tolerance is flagged for review — neutral wording, nobody is blamed.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.fuel import FuelTank, FuelTankDip, FuelTransaction
from app.schemas.fuel import DeliveryCreate, DeliveryPreviewRequest, TransferCreate
from app.services.fuel import validation as rules
from app.services.fuel.calibration import CalibrationError, dip_to_litres
from app.services.fuel.common import as_utc, site_zone, user_name
from app.services.fuel.setup_service import current_chart, get_settings, get_tank, last_dip


def _error(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=422, detail={"code": code, "message": message})


def _active_tank(db: Session, tenant: dict, tank_id: int) -> FuelTank:
    tank = get_tank(db, tenant, tank_id)
    if not tank.is_active:
        raise _error("tank_inactive", "This tank is not active")
    return tank


def _cm_to_litres(db: Session, tenant: dict, tank: FuelTank, cm: float) -> tuple[float, int]:
    chart = current_chart(db, tenant, tank.id)
    if chart is None:
        raise _error("chart_missing", "Upload a calibration chart for this tank first")
    try:
        return dip_to_litres(chart.points, cm), chart.version
    except CalibrationError as exc:
        raise _error(exc.code, str(exc)) from exc


def _before(db: Session, tenant: dict, tank: FuelTank, data: DeliveryPreviewRequest, now: datetime):
    """(litres, measured_at, source, existing dip or None, chart version)."""

    if data.before_cm is not None:
        litres, version = _cm_to_litres(db, tenant, tank, data.before_cm)
        return litres, None, "cm", None, version

    if data.before_dip_id is not None:
        dip = (
            db.query(FuelTankDip)
            .filter(
                FuelTankDip.company_id == tenant["company_id"],
                FuelTankDip.mine_id == tenant["mine_id"],
                FuelTankDip.tank_id == tank.id,
                FuelTankDip.id == data.before_dip_id,
                FuelTankDip.is_void.is_(False),
            )
            .first()
        )
        if dip is None:
            raise _error("dip_before_missing", "The dip before the delivery was not found for this tank")
    else:
        dip = last_dip(db, tenant, tank.id)
        if dip is None:
            raise _error("dip_before_required", "Dip the tank before the delivery")

    if now - as_utc(dip.measured_at) > timedelta(hours=12):
        raise _error("dip_before_old", "The last dip is more than 12 hours old. Dip the tank before the delivery")
    return float(dip.litres), as_utc(dip.measured_at), "dip", dip, dip.calibration_version


def preview(db: Session, tenant: dict, data: DeliveryPreviewRequest, now: datetime) -> dict:
    tank = _active_tank(db, tenant, data.tank_id)
    settings = get_settings(db, tenant)

    before_litres, before_at, before_source, _dip, _version = _before(db, tenant, tank, data, now)
    after_litres, _after_version = _cm_to_litres(db, tenant, tank, data.after_cm)

    if after_litres > float(tank.capacity_l) * 1.02:
        raise _error("dip_over_capacity", "The reading after the delivery is more than the tank holds")

    received = Decimal(str(after_litres)) - Decimal(str(before_litres))
    if received <= 0:
        raise _error("delivery_not_received", "The dip after is not higher than the dip before")

    invoiced = Decimal(str(data.invoiced_l))
    difference = received - invoiced
    pct = (difference / invoiced * 100).quantize(Decimal("0.01"))
    tolerance = Decimal(settings.delivery_tolerance_pct)

    return {
        "tank_id": tank.id,
        "before_litres": before_litres,
        "before_at": before_at,
        "before_source": before_source,
        "after_litres": after_litres,
        "received": float(received.quantize(Decimal("0.1"))),
        "invoiced": float(invoiced),
        "difference": float(difference.quantize(Decimal("0.1"))),
        "difference_pct": float(pct),
        "within_tolerance": abs(pct) <= tolerance,
        "tolerance_pct": float(tolerance),
    }


def create(db: Session, tenant: dict, data: DeliveryCreate, user, now: datetime) -> FuelTransaction:
    if not data.confirmed:
        raise _error("confirmation_required", "The driver and the attendant must both confirm the readings")

    tank = _active_tank(db, tenant, data.tank_id)
    result = preview(db, tenant, data, now)
    _litres, _at, _source, existing_before, before_version = _before(db, tenant, tank, data, now)

    # The dip before is stamped a minute earlier so the reconciliation
    # period before -> after contains exactly this delivery.
    if existing_before is None:
        dip_before = FuelTankDip(
            company_id=tenant["company_id"],
            mine_id=tenant["mine_id"],
            tank_id=tank.id,
            measured_at=now - timedelta(minutes=1),
            dip_cm=data.before_cm,
            litres=result["before_litres"],
            calibration_version=before_version,
            measured_by_user_id=getattr(user, "id", None),
            measured_by_name=user_name(user),
            source=data.source,
            note="Before delivery",
        )
        db.add(dip_before)
        db.flush()
    else:
        dip_before = existing_before

    _after_litres, after_version = _cm_to_litres(db, tenant, tank, data.after_cm)
    dip_after = FuelTankDip(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        tank_id=tank.id,
        measured_at=now,
        dip_cm=data.after_cm,
        litres=result["after_litres"],
        calibration_version=after_version,
        measured_by_user_id=getattr(user, "id", None),
        measured_by_name=user_name(user),
        source=data.source,
        note="After delivery",
    )
    db.add(dip_after)
    db.flush()

    flags = []
    if not result["within_tolerance"]:
        flags.append(rules.FLAG_DELIVERY_SHORT if result["difference"] < 0 else rules.FLAG_DELIVERY_OVER)

    row = FuelTransaction(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        txn_type="delivery",
        occurred_at=now,
        tank_id=tank.id,
        litres=result["received"],
        invoiced_l=data.invoiced_l,
        supplier=data.supplier.strip(),
        reference=data.reference.strip(),
        vehicle_plate=(data.vehicle_plate or "").strip() or None,
        driver_name=(data.driver_name or "").strip() or None,
        fuel_temperature_c=data.fuel_temperature_c,
        dip_before_id=dip_before.id,
        dip_after_id=dip_after.id,
        attendant_user_id=getattr(user, "id", None),
        attendant_name=user_name(user),
        created_by_user_id=getattr(user, "id", None),
        source=data.source,
        status="needs_review" if flags else "validated",
        flags=flags,
        note=data.note or None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def create_transfer(db: Session, tenant: dict, data: TransferCreate, user, now: datetime) -> FuelTransaction:
    if data.from_tank_id == data.to_tank_id:
        raise _error("transfer_same_tank", "Choose two different tanks")
    source_tank = _active_tank(db, tenant, data.from_tank_id)
    _active_tank(db, tenant, data.to_tank_id)

    occurred_at = now
    if data.occurred_at is not None:
        occurred_at = as_utc(data.occurred_at, site_zone(get_settings(db, tenant).timezone))
        if occurred_at > now + timedelta(minutes=5):
            raise _error("occurred_in_future", "The transfer time is in the future")

    row = FuelTransaction(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        txn_type="transfer",
        occurred_at=occurred_at,
        tank_id=source_tank.id,
        dest_tank_id=data.to_tank_id,
        litres=data.litres,
        attendant_user_id=getattr(user, "id", None),
        attendant_name=user_name(user),
        created_by_user_id=getattr(user, "id", None),
        source=data.source,
        status="validated",
        flags=[],
        note=data.note or None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_deliveries(db: Session, tenant: dict, limit: int = 30) -> list[FuelTransaction]:
    return (
        db.query(FuelTransaction)
        .filter(
            FuelTransaction.company_id == tenant["company_id"],
            FuelTransaction.mine_id == tenant["mine_id"],
            FuelTransaction.txn_type == "delivery",
            FuelTransaction.status != "void",
        )
        .order_by(FuelTransaction.occurred_at.desc(), FuelTransaction.id.desc())
        .limit(limit)
        .all()
    )


def delivery_difference(row: FuelTransaction) -> Optional[dict]:
    if row.invoiced_l is None:
        return None
    received = Decimal(row.litres)
    invoiced = Decimal(row.invoiced_l)
    diff = received - invoiced
    return {
        "difference": float(diff.quantize(Decimal("0.1"))),
        "difference_pct": float((diff / invoiced * 100).quantize(Decimal("0.01"))) if invoiced else None,
    }
