"""Shared equipment registry API (used by Fuel; Dispatch and
Maintenance will reuse it)."""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_administrator
from app.database import get_db
from app.models.user import User
from app.schemas.equipment import (
    EquipmentCreate,
    EquipmentResponse,
    EquipmentUpdate,
)
from app.services.audit_log_service import log_audit
from app.services.equipment_service import (
    create_equipment,
    get_equipment,
    list_equipment,
    update_equipment,
)
from app.services.tenant_service import resolve_authenticated_tenant


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/equipment",
    tags=["Equipment Registry"],
    dependencies=[Depends(get_current_user)],
)


def _audit(db: Session, user: User, action: str, entity_id: int, name: str, description: str) -> None:
    try:
        log_audit(
            db=db,
            company_id=user.company_id,
            actor_user=user,
            action=action,
            entity_type="EQUIPMENT",
            entity_id=entity_id,
            entity_name=name,
            description=description,
        )
    except Exception:  # an audit failure must not undo a saved record
        logger.exception("Audit log failed for %s %s", action, entity_id)


@router.get("", response_model=list[EquipmentResponse])
def get_equipment_list(
    active_only: bool = Query(False),
    equipment_class: Optional[str] = Query(None),
    search: Optional[str] = Query(None, max_length=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant = resolve_authenticated_tenant(db=db, current_user=current_user)
    return list_equipment(
        db,
        tenant,
        active_only=active_only,
        equipment_class=equipment_class,
        search=search,
    )


@router.post("", response_model=EquipmentResponse, status_code=201)
def add_equipment(
    data: EquipmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    tenant = resolve_authenticated_tenant(db=db, current_user=current_user)
    row = create_equipment(db, tenant, data)
    _audit(db, current_user, "CREATE_EQUIPMENT", row.id, row.code, f"Added equipment {row.code}")
    return row


@router.patch("/{equipment_id}", response_model=EquipmentResponse)
def edit_equipment(
    equipment_id: int,
    data: EquipmentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    tenant = resolve_authenticated_tenant(db=db, current_user=current_user)
    previous = get_equipment(db, tenant, equipment_id).baseline_lph
    previous = float(previous) if previous is not None else None
    row = update_equipment(db, tenant, equipment_id, data)
    changes = data.model_dump(exclude_unset=True)
    reason = changes.pop("baseline_reason", None)
    fields = ", ".join(sorted(changes))
    description = f"Updated {row.code}: {fields}"
    if "baseline_lph" in changes:
        description += f"; baseline {previous} -> {changes['baseline_lph']} L/h ({reason or 'no reason'})"
    _audit(db, current_user, "UPDATE_EQUIPMENT", row.id, row.code, description)
    return row
