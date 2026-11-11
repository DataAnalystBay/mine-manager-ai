"""Shared equipment registry (one row per machine, per tenant)."""

from __future__ import annotations

from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.equipment import Equipment
from app.schemas.equipment import EquipmentCreate, EquipmentUpdate


def _scoped(db: Session, tenant: dict):
    return db.query(Equipment).filter(
        Equipment.company_id == tenant["company_id"],
        Equipment.mine_id == tenant["mine_id"],
    )


def list_equipment(
    db: Session,
    tenant: dict,
    *,
    active_only: bool = False,
    equipment_class: Optional[str] = None,
    search: Optional[str] = None,
) -> list[Equipment]:
    query = _scoped(db, tenant)

    if active_only:
        query = query.filter(Equipment.is_active.is_(True))

    if equipment_class:
        query = query.filter(Equipment.equipment_class == equipment_class)

    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Equipment.code.ilike(pattern),
                Equipment.model.ilike(pattern),
            )
        )

    return query.order_by(Equipment.code.asc()).all()


def get_equipment(db: Session, tenant: dict, equipment_id: int) -> Equipment:
    row = _scoped(db, tenant).filter(Equipment.id == equipment_id).first()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Equipment not found",
        )

    return row


def _code_taken(
    db: Session,
    tenant: dict,
    code: str,
    exclude_id: Optional[int] = None,
) -> bool:
    query = _scoped(db, tenant).filter(Equipment.code == code)
    if exclude_id is not None:
        query = query.filter(Equipment.id != exclude_id)
    return db.query(query.exists()).scalar()


def create_equipment(
    db: Session,
    tenant: dict,
    data: EquipmentCreate,
) -> Equipment:
    if _code_taken(db, tenant, data.code):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Equipment '{data.code}' already exists at this site",
        )

    row = Equipment(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        is_active=True,
        **data.model_dump(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_equipment(
    db: Session,
    tenant: dict,
    equipment_id: int,
    data: EquipmentUpdate,
) -> Equipment:
    row = get_equipment(db, tenant, equipment_id)
    changes = data.model_dump(exclude_unset=True)
    reason = (changes.pop("baseline_reason", None) or "").strip()

    baseline_changed = (
        "baseline_lph" in changes
        and (row.baseline_lph is None) != (changes["baseline_lph"] is None)
        or (
            "baseline_lph" in changes
            and row.baseline_lph is not None
            and changes["baseline_lph"] is not None
            and float(row.baseline_lph) != float(changes["baseline_lph"])
        )
    )
    if baseline_changed and len(reason) < 3:
        raise HTTPException(
            status_code=422,
            detail={"code": "baseline_reason_required", "message": "Give a reason for changing the baseline"},
        )

    if "code" in changes and _code_taken(db, tenant, changes["code"], exclude_id=row.id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Equipment '{changes['code']}' already exists at this site",
        )

    for key, value in changes.items():
        setattr(row, key, value)

    db.commit()
    db.refresh(row)
    return row
