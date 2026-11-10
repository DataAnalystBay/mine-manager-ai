"""
Fuel Phase 2 API: stock reconciliation, deliveries, transfers and
end of shift (Target Design boards 03, M5, M6).
"""

import logging
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_fuel_recorder, require_fuel_supervisor
from app.database import get_db
from app.models.user import User
from app.schemas.fuel import (
    DeliveryCreate,
    DeliveryPreviewRequest,
    DeliveryPreviewResponse,
    ShiftCloseRequest,
    TransferCreate,
)
from app.services.audit_log_service import log_audit
from app.services.fuel import delivery_service, reconciliation, shift_service, transaction_service
from app.services.fuel.common import as_utc, local_date, site_zone, utc_now
from app.services.fuel.setup_service import get_settings, get_tank
from app.services.module_license_service import require_module


logger = logging.getLogger(__name__)

fuel_tenant = require_module("fuel")

router = APIRouter(
    prefix="/api/fuel",
    tags=["Fuel Management · Stock"],
    dependencies=[Depends(get_current_user)],
)


def _audit(db: Session, user: User, action: str, entity_type: str, entity_id, name: str, description: str) -> None:
    try:
        log_audit(
            db=db,
            company_id=user.company_id,
            actor_user=user,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            entity_name=name,
            description=description,
        )
    except Exception:  # an audit failure must not undo a saved record
        logger.exception("Audit log failed for %s %s", action, entity_id)


def _serialize(db: Session, tenant: dict, row) -> dict:
    out = transaction_service.serialize_rows(db, tenant, [row])[0]
    difference = delivery_service.delivery_difference(row)
    if difference:
        out.update(difference)
    return out


# ------------------------------------------------------------
# Reconciliation (board 03)
# ------------------------------------------------------------

@router.get("/stock/summary")
def stock_summary(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
):
    return reconciliation.site_summary(db, tenant, utc_now())


@router.get("/tanks/{tank_id}/reconciliation")
def tank_reconciliation(
    tank_id: int,
    day: Optional[date] = Query(None, alias="date"),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
):
    get_tank(db, tenant, tank_id)
    if day is None:
        day = local_date(utc_now(), site_zone(get_settings(db, tenant).timezone))
    result = reconciliation.daily_reconciliation(db, tenant, tank_id, day)
    return result or {"date": day, "tank_id": tank_id, "missing": True}


@router.get("/tanks/{tank_id}/reconciliation/history")
def tank_reconciliation_history(
    tank_id: int,
    days: int = Query(14, ge=1, le=62),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
):
    get_tank(db, tenant, tank_id)
    return reconciliation.history(db, tenant, tank_id, days, utc_now())


# ------------------------------------------------------------
# Deliveries and transfers (boards 03, M5)
# ------------------------------------------------------------

@router.get("/deliveries")
def deliveries(
    limit: int = Query(30, ge=1, le=200),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
):
    return [_serialize(db, tenant, row) for row in delivery_service.list_deliveries(db, tenant, limit)]


@router.post("/deliveries/preview", response_model=DeliveryPreviewResponse)
def delivery_preview(
    data: DeliveryPreviewRequest,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_recorder),
):
    return delivery_service.preview(db, tenant, data, utc_now())


@router.post("/deliveries", status_code=201)
def delivery_create(
    data: DeliveryCreate,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_recorder),
):
    row = delivery_service.create(db, tenant, data, current_user, utc_now())
    out = _serialize(db, tenant, row)
    _audit(
        db, current_user, "CREATE_FUEL_DELIVERY", "FUEL_TRANSACTION", row.id, out.get("tank_code") or f"#{row.id}",
        f"{row.supplier} {row.reference}: received {out['litres']} L, invoiced {out.get('invoiced_l')} L ({row.status})",
    )
    return out


@router.post("/transfers", status_code=201)
def transfer_create(
    data: TransferCreate,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_recorder),
):
    row = delivery_service.create_transfer(db, tenant, data, current_user, utc_now())
    out = _serialize(db, tenant, row)
    _audit(
        db, current_user, "CREATE_FUEL_TRANSFER", "FUEL_TRANSACTION", row.id, out.get("tank_code") or f"#{row.id}",
        f"{out['litres']} L from {out.get('tank_code')} to {out.get('dest_tank_code')}",
    )
    return out


# ------------------------------------------------------------
# End of shift (board M6)
# ------------------------------------------------------------

@router.get("/shift/current")
def shift_current(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_recorder),
):
    summary = shift_service.current_shift(db, tenant, current_user, utc_now())
    summary["handover_candidates"] = shift_service.handover_candidates(db, current_user)
    return summary


@router.post("/shift/close", status_code=201)
def shift_close(
    data: ShiftCloseRequest,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_recorder),
):
    row = shift_service.close_shift(db, tenant, data, current_user, utc_now())
    _audit(
        db, current_user, "CLOSE_FUEL_SHIFT", "FUEL_SHIFT", row.id, row.attendant_name or f"#{row.id}",
        f"{row.fills} fills, {float(row.litres)} L; handed over to {row.handover_to_name or '—'}",
    )
    return {
        "id": row.id,
        "started_at": as_utc(row.started_at),
        "closed_at": as_utc(row.closed_at),
        "fills": row.fills,
        "litres": float(row.litres),
        "handover_to_name": row.handover_to_name,
        "lines": row.lines,
    }


@router.get("/shift/closes")
def shift_closes(
    limit: int = Query(30, ge=1, le=200),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    return [
        {
            "id": row.id,
            "attendant_name": row.attendant_name,
            "started_at": as_utc(row.started_at),
            "closed_at": as_utc(row.closed_at),
            "fills": row.fills,
            "litres": float(row.litres),
            "handover_to_name": row.handover_to_name,
            "lines": row.lines,
            "note": row.note,
        }
        for row in shift_service.list_closes(db, tenant, limit)
    ]
