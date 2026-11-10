"""
Fuel Phase 4 API: actions and verified savings (Target Design board 06).
"""

import logging
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    ROLE_FUEL_ATTENDANT,
    get_current_user,
    normalize_role,
    require_fuel_supervisor,
    require_mine_management,
)
from app.database import get_db
from app.models.user import User
from app.routers.fuel_analysis import require_fuel_reader
from app.services.audit_log_service import log_audit
from app.services.fuel import action_service, anomaly_service
from app.services.fuel.common import utc_now
from app.services.module_license_service import require_module

logger = logging.getLogger(__name__)

fuel_tenant = require_module("fuel")

router = APIRouter(
    prefix="/api/fuel",
    tags=["Fuel Management · Actions"],
    dependencies=[Depends(get_current_user)],
)

SavingsType = Literal["fuel_rate", "one_off", "none"]


class ActionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: Optional[str] = Field(default=None, max_length=4000)
    anomaly_id: Optional[int] = None
    equipment_id: Optional[int] = None
    savings_type: Optional[SavingsType] = None
    owner_user_id: Optional[int] = None
    owner_name: Optional[str] = Field(default=None, max_length=255)
    owner_team: Optional[str] = Field(default=None, max_length=120)
    due_date: Optional[date] = None
    started_on: Optional[date] = None
    expected_cost: Optional[float] = Field(default=None, ge=0, le=1e12)
    expected_litres_month: Optional[float] = Field(default=None, ge=0, le=1e9)


class ActionUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=300)
    description: Optional[str] = Field(default=None, max_length=4000)
    savings_type: Optional[SavingsType] = None
    owner_user_id: Optional[int] = None
    owner_name: Optional[str] = Field(default=None, max_length=255)
    owner_team: Optional[str] = Field(default=None, max_length=120)
    due_date: Optional[date] = None
    started_on: Optional[date] = None
    done_on: Optional[date] = None
    status: Optional[Literal["assigned", "in_progress", "cancelled"]] = None
    expected_cost: Optional[float] = Field(default=None, ge=0, le=1e12)
    expected_litres_month: Optional[float] = Field(default=None, ge=0, le=1e9)
    note: Optional[str] = Field(default=None, max_length=4000)


class VerifyRequest(BaseModel):
    amount: Optional[float] = Field(default=None, ge=0, le=1e12)
    note: Optional[str] = Field(default=None, max_length=4000)


def _audit(db: Session, user: User, action: str, row, description: str) -> None:
    try:
        log_audit(
            db=db,
            company_id=user.company_id,
            actor_user=user,
            action=action,
            entity_type="FUEL_ACTION",
            entity_id=row.id,
            entity_name=row.title[:120],
            description=description,
        )
    except Exception:
        logger.exception("Audit log failed for %s %s", action, row.id)


def _owners(db: Session, user: User) -> list[dict]:
    rows = db.query(User).filter(User.company_id == user.company_id).order_by(User.full_name).all()
    return [
        {"id": u.id, "name": u.full_name or u.email, "role": u.role}
        for u in rows
        if u.is_active and normalize_role(u.role) != ROLE_FUEL_ATTENDANT
    ]


@router.get("/actions")
def actions_board(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_reader),
):
    now = utc_now()
    today = action_service._today(db, tenant, now)
    rows = action_service.list_actions(db, tenant)
    for row in rows:
        if row.status == "measuring":
            action_service.measure(db, tenant, row, now)
    db.commit()
    return {
        "summary": action_service.summary(db, tenant, now, rows),
        "items": [action_service.serialize(row, today) for row in rows],
        "owners": _owners(db, current_user),
        "can_edit": normalize_role(current_user.role) in {"superintendent", "mine manager", "general manager", "administrator"},
        "can_verify": anomaly_service.is_manager(current_user),
    }


@router.get("/actions/{action_id}")
def action_detail(
    action_id: int,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_reader),
):
    row = action_service.get_action(db, tenant, action_id)
    return action_service.detail(db, tenant, row, utc_now(), current_user)


@router.post("/actions", status_code=201)
def action_create(
    data: ActionCreate,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    now = utc_now()
    row = action_service.create_action(db, tenant, data, current_user, now)
    _audit(db, current_user, "CREATE_FUEL_ACTION", row, f"{row.title} · owner {row.owner_name or '—'} · due {row.due_date or '—'}")
    return action_service.detail(db, tenant, row, now, current_user)


@router.patch("/actions/{action_id}")
def action_update(
    action_id: int,
    data: ActionUpdate,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    now = utc_now()
    row = action_service.update_action(db, tenant, action_id, data, current_user, now)
    fields = ", ".join(sorted(data.model_dump(exclude_unset=True)))
    _audit(db, current_user, "UPDATE_FUEL_ACTION", row, f"Updated {fields}; status {row.status}")
    return action_service.detail(db, tenant, row, now, current_user)


@router.post("/actions/{action_id}/measure")
def action_measure(
    action_id: int,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    now = utc_now()
    row = action_service.get_action(db, tenant, action_id)
    action_service.measure(db, tenant, row, now)
    db.commit()
    return action_service.detail(db, tenant, row, now, current_user)


@router.post("/actions/{action_id}/verify")
def action_verify(
    action_id: int,
    data: VerifyRequest,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mine_management),
):
    now = utc_now()
    row = action_service.verify(db, tenant, action_id, data, current_user, now)
    _audit(
        db, current_user, "VERIFY_FUEL_SAVING", row,
        f"Verified {row.savings_type}: {float(row.verified_litres or 0)} L, ₮{float(row.verified_cost or 0):,.0f}",
    )
    return action_service.detail(db, tenant, row, now, current_user)
