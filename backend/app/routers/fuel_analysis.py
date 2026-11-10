"""
Fuel Phase 3 API: Overview, Consumption, baselines and monthly plans
(Target Design boards 01 and 04).
"""

import logging
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    ROLE_FUEL_ATTENDANT,
    get_current_user,
    normalize_role,
    require_administrator,
    require_fuel_supervisor,
)
from app.database import get_db
from app.models.user import User
from app.services.audit_log_service import log_audit
from app.services.fuel import anomaly_service, consumption, overview_service, plan_service
from app.services.fuel.common import local_date, site_zone, utc_now
from app.services.fuel.setup_service import get_settings
from app.services.module_license_service import require_module

logger = logging.getLogger(__name__)

fuel_tenant = require_module("fuel")

MAX_RANGE_DAYS = 92

router = APIRouter(
    prefix="/api/fuel",
    tags=["Fuel Management · Analysis"],
    dependencies=[Depends(get_current_user)],
)


def require_fuel_reader(current_user: User = Depends(get_current_user)) -> User:
    """Managers' pages: every signed-in role except Fuel Attendants,
    who work on the phone screens."""

    if normalize_role(current_user.role) == ROLE_FUEL_ATTENDANT:
        raise HTTPException(status_code=403, detail="Fuel Attendants use the phone screens")
    return current_user


class PlanRequest(BaseModel):
    litres: Optional[float] = Field(default=None, gt=0, le=100_000_000)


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
    except Exception:
        logger.exception("Audit log failed for %s %s", action, entity_id)


@router.get("/overview")
def fuel_overview(
    month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_reader),
):
    now = utc_now()
    anomaly_service.detect_if_stale(db, tenant, now)
    return overview_service.overview(
        db, tenant, current_user, now, plan_service.parse_month(month) if month else None
    )


@router.get("/consumption")
def fuel_consumption(
    date_from: Optional[date] = Query(None, alias="from"),
    date_to: Optional[date] = Query(None, alias="to"),
    equipment_class: Optional[str] = Query(None, alias="class", max_length=30),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_reader),
):
    now = utc_now()
    today = local_date(now, site_zone(get_settings(db, tenant).timezone))
    last = date_to or today
    first = date_from or last.replace(day=1)
    if first > last:
        raise HTTPException(status_code=422, detail={"code": "range_invalid", "message": "From must be before to"})
    if (last - first).days >= MAX_RANGE_DAYS:
        raise HTTPException(status_code=422, detail={"code": "range_too_long", "message": "Choose at most 92 days"})
    anomaly_service.detect_if_stale(db, tenant, now)
    return consumption.consumption(
        db, tenant, first, last, equipment_class, open_cases=anomaly_service.open_lph_cases(db, tenant)
    )


@router.get("/baselines")
def fuel_baselines(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_reader),
):
    """Class medians of the last 30 days and each unit's baseline."""

    now = utc_now()
    today = local_date(now, site_zone(get_settings(db, tenant).timezone))
    data = consumption.consumption(db, tenant, today - timedelta(days=consumption.BASELINE_DAYS - 1), today)
    return {
        "classes": data["baselines"],
        "min_rates": consumption.MIN_BASELINE_RATES,
        "days": consumption.BASELINE_DAYS,
        "units": [
            {
                "equipment_id": u["equipment_id"],
                "code": u["code"],
                "equipment_class": u["equipment_class"],
                "baseline": u["baseline"],
                "baseline_source": u["baseline_source"],
            }
            for u in data["units"]
        ],
    }


@router.get("/plans")
def fuel_plans(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    return [plan_service.serialize(row) for row in plan_service.list_plans(db, tenant)]


@router.put("/plans/{month}")
def fuel_plan_set(
    month: str,
    data: PlanRequest,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    first = plan_service.parse_month(month)
    row = plan_service.set_plan(db, tenant, first, data.litres, current_user)
    _audit(
        db, current_user, "SET_FUEL_PLAN", "FUEL_PLAN", row.id if row else None, first.isoformat()[:7],
        f"Fuel plan {first.isoformat()[:7]}: {data.litres if data.litres is not None else 'removed'} L",
    )
    return plan_service.serialize(row) if row else {"month": first.isoformat()[:7], "litres": None}
