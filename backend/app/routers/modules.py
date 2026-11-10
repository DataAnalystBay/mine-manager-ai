from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.user import User
from app.services.module_license_service import enabled_modules
from app.services.tenant_service import resolve_authenticated_tenant


router = APIRouter(
    prefix="/api/modules",
    tags=["Modules"],
)


@router.get("")
def get_enabled_modules(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Modules licensed to the caller's site, e.g. {"core": true, "fuel": false}."""

    tenant = resolve_authenticated_tenant(db=db, current_user=current_user)
    return enabled_modules(db, tenant["company_id"], tenant["mine_id"])
