"""
Fuel Phase 3 API: anomalies, investigations and closing them
(Target Design boards 05 and 11). Superintendent and above.
"""

import logging
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_fuel_supervisor
from app.database import get_db
from app.models.fuel import ANOMALY_KINDS
from app.models.user import User
from app.services.audit_log_service import log_audit
from app.services.fuel import action_service, anomaly_service
from app.services.fuel.common import utc_now
from app.services.module_license_service import require_module

logger = logging.getLogger(__name__)

fuel_tenant = require_module("fuel")

router = APIRouter(
    prefix="/api/fuel",
    tags=["Fuel Management · Anomalies"],
    dependencies=[Depends(get_current_user)],
)


class EvidenceRef(BaseModel):
    type: Literal["transaction", "dip"]
    id: int


class CloseRequest(BaseModel):
    kind: Literal["explained", "dismissed"]
    reason: str = Field(min_length=1, max_length=40)
    note: Optional[str] = Field(default=None, max_length=4000)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list, max_length=50)
    visibility: Optional[Literal["team", "restricted"]] = None


def _detail(db: Session, tenant: dict, row, user: User) -> dict:
    out = anomaly_service.detail(db, tenant, row)
    out["can_restrict"] = anomaly_service.is_manager(user)
    today = action_service._today(db, tenant, utc_now())
    out["actions"] = [action_service.serialize(a, today) for a in action_service.for_anomaly(db, tenant, row.id)]
    return out


def _audit(db: Session, user: User, action: str, row, description: str) -> None:
    try:
        log_audit(
            db=db,
            company_id=user.company_id,
            actor_user=user,
            action=action,
            entity_type="FUEL_ANOMALY",
            entity_id=row.id,
            entity_name=f"{row.kind} #{row.id}",
            description=description,
        )
    except Exception:
        logger.exception("Audit log failed for %s %s", action, row.id)


@router.get("/anomalies")
def anomalies(
    status: Optional[Literal["active", "open", "investigating", "closed"]] = Query(None),
    kind: Optional[str] = Query(None, max_length=30),
    subject_id: Optional[int] = Query(None),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    if kind and kind not in ANOMALY_KINDS:
        kind = None
    anomaly_service.detect_if_stale(db, tenant, utc_now())
    rows = anomaly_service.list_anomalies(db, tenant, current_user, status, kind)
    if subject_id is not None:
        rows = [row for row in rows if row.subject_id == subject_id]
    return {
        "counts": anomaly_service.open_counts(db, tenant, current_user),
        "can_restrict": anomaly_service.is_manager(current_user),
        "items": [anomaly_service.serialize(row) for row in rows[:200]],
    }


@router.post("/anomalies/detect")
def anomalies_detect(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    return anomaly_service.detect_if_stale(db, tenant, utc_now(), force=True) or {}


@router.get("/anomalies/{anomaly_id}")
def anomaly_detail(
    anomaly_id: int,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    row = anomaly_service.get_anomaly(db, tenant, anomaly_id, current_user)
    return _detail(db, tenant, row, current_user)


@router.post("/anomalies/{anomaly_id}/investigate")
def anomaly_investigate(
    anomaly_id: int,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    row = anomaly_service.start_investigation(db, tenant, anomaly_id, current_user, utc_now())
    _audit(db, current_user, "INVESTIGATE_FUEL_ANOMALY", row, f"Investigation opened: {row.kind}")
    return _detail(db, tenant, row, current_user)


@router.post("/anomalies/{anomaly_id}/close")
def anomaly_close(
    anomaly_id: int,
    data: CloseRequest,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    row = anomaly_service.close(db, tenant, anomaly_id, data, current_user, utc_now())
    _audit(
        db, current_user, "CLOSE_FUEL_ANOMALY", row,
        f"{row.close_kind}: {row.close_reason}; {len(row.evidence_refs or [])} records; visibility {row.visibility}",
    )
    return _detail(db, tenant, row, current_user)
