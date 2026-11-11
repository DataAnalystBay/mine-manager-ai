"""
Mine Dispatch Excel import (Phase D3): shift plan, trips, delays.
The same four steps as Fuel's import page. Imports are supervisor work
(Superintendent and above).
"""

from __future__ import annotations

import logging
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import require_dispatch_approver
from app.database import get_db
from app.models.user import User
from app.services.audit_log_service import log_audit
from app.services.dispatch import alert_service, import_service
from app.services.dispatch.common import utc_now
from app.services.module_license_service import require_module


logger = logging.getLogger(__name__)

dispatch_tenant = require_module("dispatch")

router = APIRouter(prefix="/api/dispatch", tags=["Mine Dispatch · Import"])


class MappingRequest(BaseModel):
    mapping: dict[str, Optional[int]]
    options: dict[str, Optional[str | int]] = Field(default_factory=dict)


class AliasMatch(BaseModel):
    kind: Literal["equipment", "point", "material", "reason"]
    value: str = Field(min_length=1, max_length=120)
    target_id: int


class AliasRequest(BaseModel):
    matches: list[AliasMatch]


def _audit(db: Session, user: User, action: str, batch_id: int, name: str, description: str) -> None:
    try:
        log_audit(
            db=db, company_id=user.company_id, actor_user=user, action=action, entity_type="DISPATCH_IMPORT",
            entity_id=batch_id, entity_name=name, description=description,
        )
    except Exception:  # an audit failure must not undo the import
        logger.exception("Audit log failed for %s %s", action, batch_id)


@router.get("/imports/template/{dataset}")
def import_template(
    dataset: str,
    tenant: dict = Depends(dispatch_tenant),
    _: User = Depends(require_dispatch_approver),
):
    return Response(
        content=import_service.template_bytes(dataset),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="dispatch_{dataset}_template.xlsx"'},
    )


@router.get("/imports")
def import_history(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_approver),
):
    return [import_service.serialize_batch(batch) for batch in import_service.list_batches(db, tenant)]


@router.post("/imports", status_code=201)
async def import_upload(
    dataset: str = Form(...),
    file: UploadFile = File(...),
    shift_id: Optional[int] = Form(None),
    date_format: Optional[str] = Form(None),
    date_basis: Optional[str] = Form(None),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_approver),
):
    raw = await file.read(import_service.MAX_BYTES + 1)
    options = {key: value for key, value in (("shift_id", shift_id), ("date_format", date_format),
                                             ("date_basis", date_basis)) if value is not None}
    batch = import_service.create_batch(db, tenant, dataset, file.filename or "upload", raw, current_user, options)
    import_service.validate(db, tenant, batch, utc_now(), current_user)
    return import_service.serialize_batch(batch, include_columns=True)


@router.get("/imports/{batch_id}")
def import_detail(
    batch_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_approver),
):
    return import_service.serialize_batch(import_service.get_batch(db, tenant, batch_id), include_columns=True)


@router.put("/imports/{batch_id}/mapping")
def import_mapping(
    batch_id: int,
    data: MappingRequest,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_approver),
):
    batch = import_service.get_batch(db, tenant, batch_id)
    import_service.set_mapping(db, tenant, batch, data.mapping, data.options)
    import_service.validate(db, tenant, batch, utc_now(), current_user)
    return import_service.serialize_batch(batch, include_columns=True)


@router.post("/imports/{batch_id}/check")
def import_check(
    batch_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_approver),
):
    batch = import_service.get_batch(db, tenant, batch_id)
    import_service.validate(db, tenant, batch, utc_now(), current_user)
    return import_service.serialize_batch(batch, include_columns=True)


@router.post("/imports/{batch_id}/aliases")
def import_aliases(
    batch_id: int,
    data: AliasRequest,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_approver),
):
    batch = import_service.get_batch(db, tenant, batch_id)
    import_service.save_aliases(db, tenant, [match.model_dump() for match in data.matches])
    import_service.validate(db, tenant, batch, utc_now(), current_user)
    return import_service.serialize_batch(batch, include_columns=True)


@router.post("/imports/{batch_id}/commit")
def import_commit(
    batch_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_approver),
):
    batch = import_service.get_batch(db, tenant, batch_id)
    summary = import_service.commit(db, tenant, batch, current_user, utc_now())
    alert_service.evaluate_quietly(db, tenant, utc_now())
    _audit(
        db, current_user, "IMPORT_DISPATCH_RECORDS", batch.id, batch.filename,
        f"{batch.dataset}: {summary['imported']} imported, {summary.get('needs_review', 0)} to review, "
        f"{summary['duplicate']} duplicates skipped, {summary['error']} not imported",
    )
    return import_service.serialize_batch(batch)


@router.post("/imports/{batch_id}/undo")
def import_undo(
    batch_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_approver),
):
    batch = import_service.get_batch(db, tenant, batch_id)
    count = import_service.undo(db, tenant, batch, current_user, utc_now())
    alert_service.evaluate_quietly(db, tenant, utc_now())
    _audit(db, current_user, "UNDO_DISPATCH_IMPORT", batch.id, batch.filename, f"Undid {batch.dataset}: {count} records")
    return {**import_service.serialize_batch(batch), "undone": count}
