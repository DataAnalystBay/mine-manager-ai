"""
Module licensing per mine (site).

Core Intelligence is implicit: every existing customer keeps it
without a row. Other modules are off until a `mine_modules` row with
status "active" exists for the tenant.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.module_license import MineModule
from app.models.user import User
from app.services.tenant_service import resolve_authenticated_tenant


CORE_MODULE = "core"

# Modules this release knows about. Dispatch and Data Management
# join this list when they ship.
LICENSABLE_MODULES = ("fuel",)

MODULE_LABELS = {
    "fuel": "Fuel Management",
}


def is_module_enabled(
    db: Session,
    company_id: int,
    mine_id: int,
    module_key: str,
) -> bool:
    if module_key == CORE_MODULE:
        return True

    row = (
        db.query(MineModule)
        .filter(
            MineModule.company_id == company_id,
            MineModule.mine_id == mine_id,
            MineModule.module_key == module_key,
        )
        .first()
    )

    return bool(row and row.status == "active")


def enabled_modules(
    db: Session,
    company_id: int,
    mine_id: int,
) -> dict[str, bool]:
    result = {CORE_MODULE: True}

    for key in LICENSABLE_MODULES:
        result[key] = is_module_enabled(db, company_id, mine_id, key)

    return result


def ensure_module_enabled(
    db: Session,
    tenant: dict,
    module_key: str,
) -> None:
    if not is_module_enabled(
        db,
        tenant["company_id"],
        tenant["mine_id"],
        module_key,
    ):
        label = MODULE_LABELS.get(module_key, module_key)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"The {label} module is not enabled for this site",
        )


def require_module(module_key: str) -> Callable:
    """
    FastAPI dependency factory: resolves the caller's tenant and
    refuses the request when the module is not licensed.

    Usage:
        tenant: dict = Depends(require_module("fuel"))
    """

    def dependency(
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
    ) -> dict:
        tenant = resolve_authenticated_tenant(
            db=db,
            current_user=current_user,
        )
        ensure_module_enabled(db, tenant, module_key)
        return tenant

    dependency.__name__ = f"require_{module_key}_module"
    return dependency


def enable_module(
    db: Session,
    company_id: int,
    mine_id: int,
    module_key: str,
    notes: str | None = None,
) -> MineModule:
    if module_key not in LICENSABLE_MODULES:
        raise ValueError(f"Unknown module '{module_key}'")

    row = (
        db.query(MineModule)
        .filter(
            MineModule.company_id == company_id,
            MineModule.mine_id == mine_id,
            MineModule.module_key == module_key,
        )
        .first()
    )

    if row is None:
        row = MineModule(
            company_id=company_id,
            mine_id=mine_id,
            module_key=module_key,
            status="active",
            notes=notes,
        )
        db.add(row)
    else:
        row.status = "active"
        if notes:
            row.notes = notes

    db.commit()
    db.refresh(row)
    return row
