"""
Fuel Management API, Phase 1 (Target Design canvas v17).

Every endpoint needs the Fuel module licensed for the caller's site.
company_id and mine_id always come from the authenticated user,
never from the request.
"""

import logging
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    get_current_user,
    require_administrator,
    require_fuel_recorder,
    require_fuel_supervisor,
)
from app.database import get_db
from app.models.user import User
from app.schemas.fuel import (
    CalibrationResponse,
    CorrectionRequest,
    DipCreate,
    DipPreviewRequest,
    DipPreviewResponse,
    DipResponse,
    FillCheckRequest,
    FillCheckResponse,
    FillCreate,
    FillCreateResponse,
    HistoryEntry,
    PriceCreate,
    PriceResponse,
    SettingsResponse,
    SettingsUpdate,
    SetupProgressResponse,
    TankCreate,
    TankResponse,
    TankUpdate,
    TodayResponse,
    TransactionListResponse,
    TransactionResponse,
)
from app.services.audit_log_service import log_audit
from app.services.fuel import dip_service, setup_service, transaction_service
from app.services.fuel.calibration import CalibrationError, parse_chart_csv
from app.services.fuel.common import utc_now
from app.services.fuel.setup_service import serialize_dip
from app.services.module_license_service import require_module


logger = logging.getLogger(__name__)

fuel_tenant = require_module("fuel")

router = APIRouter(
    prefix="/api/fuel",
    tags=["Fuel Management"],
    dependencies=[Depends(get_current_user)],
)

MAX_CHART_BYTES = 512 * 1024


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


# ------------------------------------------------------------
# Settings, tanks, charts, prices (board 08)
# ------------------------------------------------------------

@router.get("/settings", response_model=SettingsResponse)
def read_settings(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
):
    return setup_service.get_settings(db, tenant)


@router.put("/settings", response_model=SettingsResponse)
def change_settings(
    data: SettingsUpdate,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.update_settings(db, tenant, data)
    fields = ", ".join(sorted(data.model_dump(exclude_unset=True)))
    _audit(db, current_user, "UPDATE_FUEL_SETTINGS", "FUEL_SETTINGS", row.id, "Fuel rules", f"Changed {fields}")
    return row


@router.get("/tanks", response_model=list[TankResponse])
def read_tanks(
    active_only: bool = Query(False),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
):
    return [
        setup_service.serialize_tank(db, tenant, tank)
        for tank in setup_service.list_tanks(db, tenant, active_only=active_only)
    ]


@router.post("/tanks", response_model=TankResponse, status_code=201)
def add_tank(
    data: TankCreate,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    tank = setup_service.create_tank(db, tenant, data)
    _audit(db, current_user, "CREATE_FUEL_TANK", "FUEL_TANK", tank.id, tank.code, f"Added tank {tank.code}")
    return setup_service.serialize_tank(db, tenant, tank)


@router.patch("/tanks/{tank_id}", response_model=TankResponse)
def edit_tank(
    tank_id: int,
    data: TankUpdate,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    tank = setup_service.update_tank(db, tenant, tank_id, data)
    _audit(db, current_user, "UPDATE_FUEL_TANK", "FUEL_TANK", tank.id, tank.code, f"Updated tank {tank.code}")
    return setup_service.serialize_tank(db, tenant, tank)


@router.get("/tanks/{tank_id}/calibration", response_model=Optional[CalibrationResponse])
def read_calibration(
    tank_id: int,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
):
    setup_service.get_tank(db, tenant, tank_id)
    chart = setup_service.current_chart(db, tenant, tank_id)
    if chart is None:
        return None
    return {
        "tank_id": chart.tank_id,
        "version": chart.version,
        "points": chart.points,
        "uploaded_by_name": chart.uploaded_by_name,
        "created_at": chart.created_at,
    }


@router.post("/tanks/{tank_id}/calibration", response_model=CalibrationResponse, status_code=201)
async def upload_calibration(
    tank_id: int,
    file: UploadFile = File(...),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    raw = await file.read(MAX_CHART_BYTES + 1)
    if len(raw) > MAX_CHART_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="The chart file is too large (max 512 KB)",
        )

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1251", errors="replace")

    try:
        points = parse_chart_csv(text)
    except CalibrationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc

    chart = setup_service.upload_chart(db, tenant, tank_id, points, current_user)
    tank = setup_service.get_tank(db, tenant, tank_id)
    _audit(
        db, current_user, "UPLOAD_FUEL_CHART", "FUEL_TANK", tank.id, tank.code,
        f"Calibration chart v{chart.version} for {tank.code} ({len(points)} rows)",
    )
    return {
        "tank_id": chart.tank_id,
        "version": chart.version,
        "points": chart.points,
        "uploaded_by_name": chart.uploaded_by_name,
        "created_at": chart.created_at,
    }


@router.get("/prices", response_model=list[PriceResponse])
def read_prices(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
):
    return setup_service.list_prices(db, tenant)


@router.post("/prices", response_model=PriceResponse, status_code=201)
def add_price(
    data: PriceCreate,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.create_price(db, tenant, data, current_user)
    _audit(
        db, current_user, "CREATE_FUEL_PRICE", "FUEL_PRICE", row.id, row.fuel_type,
        f"₮{row.price_per_l} / L {row.fuel_type} from {row.effective_from}",
    )
    return row


@router.get("/setup-progress", response_model=SetupProgressResponse)
def read_setup_progress(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return setup_service.setup_progress(db, tenant, current_user.company_id, utc_now())


# ------------------------------------------------------------
# Fills (boards 02, M1, M2, M3)
# ------------------------------------------------------------

@router.post("/transactions/check", response_model=FillCheckResponse)
def check_fill(
    data: FillCheckRequest,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_recorder),
):
    return transaction_service.check_fill(db, tenant, data, utc_now())


@router.post("/transactions", response_model=FillCreateResponse, status_code=201)
def add_fill(
    data: FillCreate,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_recorder),
):
    row, check = transaction_service.create_fill(db, tenant, data, current_user, utc_now())
    serialized = transaction_service.serialize_rows(db, tenant, [row])[0]
    _audit(
        db, current_user, "CREATE_FUEL_FILL", "FUEL_TRANSACTION", row.id,
        serialized.get("equipment_code") or f"#{row.id}",
        f"{serialized['litres']} L to {serialized.get('equipment_code')} ({row.status})",
    )
    return {"transaction": serialized, "check": check}


@router.get("/transactions", response_model=TransactionListResponse)
def read_transactions(
    txn_type: Optional[str] = Query("fill"),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    equipment_class: Optional[str] = Query(None),
    tank_id: Optional[int] = Query(None),
    source: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None, max_length=100),
    flag: Optional[str] = Query(None, max_length=40),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
):
    return transaction_service.list_transactions(
        db,
        tenant,
        txn_type=txn_type or None,
        date_from=date_from,
        date_to=date_to,
        equipment_class=equipment_class,
        tank_id=tank_id,
        source=source,
        status_filter=status_filter,
        search=search,
        flag=flag,
        page=page,
        page_size=page_size,
    )


@router.patch("/transactions/{transaction_id}", response_model=TransactionResponse)
def correct_fill(
    transaction_id: int,
    data: CorrectionRequest,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    row = transaction_service.correct_transaction(db, tenant, transaction_id, data, current_user, utc_now())
    serialized = transaction_service.serialize_rows(db, tenant, [row])[0]
    _audit(
        db, current_user, "VOID_FUEL_FILL" if data.void else "CORRECT_FUEL_FILL",
        "FUEL_TRANSACTION", row.id, serialized.get("equipment_code") or f"#{row.id}",
        f"Reason: {data.reason}",
    )
    return serialized


@router.get("/transactions/{transaction_id}/history", response_model=list[HistoryEntry])
def read_history(
    transaction_id: int,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
):
    return transaction_service.transaction_history(db, tenant, transaction_id)


@router.get("/today", response_model=TodayResponse)
def read_today(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_recorder),
):
    return transaction_service.today_for_user(db, tenant, current_user, utc_now())


# ------------------------------------------------------------
# Dips (board M4)
# ------------------------------------------------------------

@router.post("/dips/preview", response_model=DipPreviewResponse)
def preview_dip(
    data: DipPreviewRequest,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_recorder),
):
    return dip_service.preview_dip(db, tenant, data.tank_id, data.dip_cm)


@router.post("/dips", response_model=DipResponse, status_code=201)
def add_dip(
    data: DipCreate,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_recorder),
):
    row = dip_service.record_dip(db, tenant, data, current_user, utc_now())
    tank = setup_service.get_tank(db, tenant, row.tank_id)
    _audit(
        db, current_user, "CREATE_FUEL_DIP", "FUEL_TANK", tank.id, tank.code,
        f"Dip {tank.code}: {float(row.litres)} L",
    )
    return serialize_dip(row, tank.code)


@router.get("/dips", response_model=list[DipResponse])
def read_dips(
    tank_id: Optional[int] = Query(None),
    limit: int = Query(50, ge=1, le=500),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
):
    return dip_service.list_dips(db, tenant, tank_id=tank_id, limit=limit)
