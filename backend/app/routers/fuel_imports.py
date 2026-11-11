"""
Fuel Phase 2 API: Excel / CSV import and data quality (board 07).
Imports are supervisor work (Superintendent and above).
"""

import logging
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_fuel_supervisor
from app.database import get_db
from app.models.user import User
from app.services.audit_log_service import log_audit
from app.services.fuel import import_service, quality_service
from app.services.fuel.common import local_date, site_zone, utc_now
from app.services.fuel.setup_service import get_settings
from app.services.module_license_service import require_module


logger = logging.getLogger(__name__)

fuel_tenant = require_module("fuel")

router = APIRouter(
    prefix="/api/fuel",
    tags=["Fuel Management · Import"],
    dependencies=[Depends(get_current_user)],
)


class MappingRequest(BaseModel):
    mapping: dict[str, Optional[int]]
    options: dict[str, str] = Field(default_factory=dict)


class AliasMatch(BaseModel):
    kind: str
    value: str = Field(min_length=1, max_length=120)
    target_id: int


class AliasRequest(BaseModel):
    matches: list[AliasMatch]


def _audit(db: Session, user: User, action: str, batch_id: int, name: str, description: str) -> None:
    try:
        log_audit(
            db=db,
            company_id=user.company_id,
            actor_user=user,
            action=action,
            entity_type="FUEL_IMPORT",
            entity_id=batch_id,
            entity_name=name,
            description=description,
        )
    except Exception:
        logger.exception("Audit log failed for %s %s", action, batch_id)


@router.get("/data-quality")
def data_quality(
    month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
):
    now = utc_now()
    if month:
        year, number = (int(part) for part in month.split("-"))
        day = date(year, number, 1)
    else:
        day = local_date(now, site_zone(get_settings(db, tenant).timezone))
    return quality_service.month_quality(db, tenant, day, now)


@router.get("/imports/templates/{dataset}")
def import_template(
    dataset: str,
    tenant: dict = Depends(fuel_tenant),
):
    content = import_service.template_bytes(dataset)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="fuel_{dataset}_template.xlsx"'},
    )


@router.get("/imports")
def import_history(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    return [import_service.serialize_batch(batch) for batch in import_service.list_batches(db, tenant)]


@router.post("/imports", status_code=201)
async def import_upload(
    dataset: str = Form(...),
    file: UploadFile = File(...),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    raw = await file.read(import_service.MAX_BYTES + 1)
    batch = import_service.create_batch(db, tenant, dataset, file.filename or "upload", raw, current_user)
    import_service.validate(db, tenant, batch, utc_now())
    return import_service.serialize_batch(batch, include_columns=True)


@router.get("/imports/{batch_id}")
def import_detail(
    batch_id: int,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    return import_service.serialize_batch(import_service.get_batch(db, tenant, batch_id), include_columns=True)


@router.put("/imports/{batch_id}/mapping")
def import_mapping(
    batch_id: int,
    data: MappingRequest,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    batch = import_service.get_batch(db, tenant, batch_id)
    import_service.set_mapping(db, tenant, batch, data.mapping, data.options)
    import_service.validate(db, tenant, batch, utc_now())
    return import_service.serialize_batch(batch, include_columns=True)


@router.post("/imports/{batch_id}/aliases")
def import_aliases(
    batch_id: int,
    data: AliasRequest,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    batch = import_service.get_batch(db, tenant, batch_id)
    import_service.save_aliases(db, tenant, [match.model_dump() for match in data.matches])
    import_service.validate(db, tenant, batch, utc_now())
    return import_service.serialize_batch(batch, include_columns=True)


@router.post("/imports/{batch_id}/commit")
def import_commit(
    batch_id: int,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    batch = import_service.get_batch(db, tenant, batch_id)
    summary = import_service.commit(db, tenant, batch, current_user, utc_now())
    _audit(
        db, current_user, "IMPORT_FUEL_RECORDS", batch.id, batch.filename,
        f"{batch.dataset}: {summary['imported']} imported, {summary['review']} to review, "
        f"{summary['duplicate']} duplicates skipped, {summary['error']} not imported",
    )
    return import_service.serialize_batch(batch)


@router.post("/imports/{batch_id}/undo")
def import_undo(
    batch_id: int,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_supervisor),
):
    batch = import_service.get_batch(db, tenant, batch_id)
    count = import_service.undo(db, tenant, batch, current_user, utc_now())
    _audit(db, current_user, "UNDO_FUEL_IMPORT", batch.id, batch.filename, f"Undid {count} {batch.dataset} records")
    return {**import_service.serialize_batch(batch), "voided": count}
