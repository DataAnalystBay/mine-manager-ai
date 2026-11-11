"""
Module licensing per mine (site).

Core Intelligence is on by default: every existing customer keeps it
without a row. A `mine_modules` row for "core" with status "suspended"
switches it off, so a site can buy only Fuel or only Dispatch (Dispatch
plan, decision T1).

Other modules are off until a `mine_modules` row with status "active"
exists for the tenant.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.auth.dependencies import decode_access_token, get_current_user
from app.database import get_db
from app.models.module_license import MineModule
from app.models.user import User
from app.services.tenant_service import resolve_authenticated_tenant


CORE_MODULE = "core"

# Modules a site can buy on top of (or instead of) Core.
LICENSABLE_MODULES = ("fuel", "dispatch")

# Every module the switch-on / switch-off tools accept.
SWITCHABLE_MODULES = (CORE_MODULE,) + LICENSABLE_MODULES

MODULE_STATUSES = ("active", "suspended")

MODULE_LABELS = {
    "core": "Core Intelligence",
    "fuel": "Fuel Management",
    "dispatch": "Mine Dispatch",
}


def _module_row(
    db: Session,
    company_id: int,
    mine_id: int,
    module_key: str,
) -> Optional[MineModule]:
    return (
        db.query(MineModule)
        .filter(
            MineModule.company_id == company_id,
            MineModule.mine_id == mine_id,
            MineModule.module_key == module_key,
        )
        .first()
    )


def is_module_enabled(
    db: Session,
    company_id: int,
    mine_id: int,
    module_key: str,
) -> bool:
    row = _module_row(db, company_id, mine_id, module_key)

    if module_key == CORE_MODULE:
        # No row = an existing Core customer: Core stays on.
        return row is None or row.status == "active"

    return bool(row and row.status == "active")


def enabled_modules(
    db: Session,
    company_id: int,
    mine_id: int,
) -> dict[str, bool]:
    result = {CORE_MODULE: is_module_enabled(db, company_id, mine_id, CORE_MODULE)}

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


# Reads the bearer token if there is one, without failing when there
# is none: Core routers keep deciding authentication themselves.
_optional_bearer = OAuth2PasswordBearer(
    tokenUrl="/api/auth/login",
    auto_error=False,
)


def require_core_module(
    token: Optional[str] = Depends(_optional_bearer),
    db: Session = Depends(get_db),
) -> None:
    """
    Router-level guard for the Core Intelligence APIs.

    Refuses a signed-in user whose site has Core switched off. Requests
    without a valid token pass through unchanged, so public endpoints
    stay public and protected ones still answer 401 as before.
    """

    if not token:
        return

    try:
        payload = decode_access_token(token)
    except HTTPException:
        return

    user = (
        db.query(User)
        .filter(
            User.id == payload["user_id"],
            User.company_id == payload["company_id"],
        )
        .first()
    )
    if user is None:
        return

    try:
        tenant = resolve_authenticated_tenant(db=db, current_user=user)
    except HTTPException:
        return

    ensure_module_enabled(db, tenant, CORE_MODULE)


def _set_module_status(
    db: Session,
    company_id: int,
    mine_id: int,
    module_key: str,
    new_status: str,
    notes: str | None = None,
) -> MineModule:
    if module_key not in SWITCHABLE_MODULES:
        raise ValueError(f"Unknown module '{module_key}'")
    if new_status not in MODULE_STATUSES:
        raise ValueError(f"Unknown module status '{new_status}'")

    row = _module_row(db, company_id, mine_id, module_key)

    if row is None:
        row = MineModule(
            company_id=company_id,
            mine_id=mine_id,
            module_key=module_key,
            status=new_status,
            notes=notes,
        )
        db.add(row)
    else:
        row.status = new_status
        if notes:
            row.notes = notes

    db.commit()
    db.refresh(row)
    return row


def enable_module(
    db: Session,
    company_id: int,
    mine_id: int,
    module_key: str,
    notes: str | None = None,
) -> MineModule:
    return _set_module_status(db, company_id, mine_id, module_key, "active", notes)


def suspend_module(
    db: Session,
    company_id: int,
    mine_id: int,
    module_key: str,
    notes: str | None = None,
) -> MineModule:
    """Switch a module off for a site. For "core" this hides Core Intelligence."""

    return _set_module_status(db, company_id, mine_id, module_key, "suspended", notes)
