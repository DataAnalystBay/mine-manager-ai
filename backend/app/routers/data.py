"""
Data Management API (Phase 1, Data Foundation).

Works for every site (the Essential tier comes with any module) and does
not need Core to be switched on. Superintendents and above use it; undo
and source owners are for Mine Managers and above.
"""

from __future__ import annotations

import io
import logging
from datetime import date, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from openpyxl import Workbook
from openpyxl.styles import Font
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    ROLE_ADMINISTRATOR,
    ROLE_GENERAL_MANAGER,
    ROLE_MINE_MANAGER,
    get_current_user,
    normalize_role,
    require_mine_management,
    require_report_uploader,
)
from app.database import get_db
from app.models.user import User
from app.services import module_license_service, tenant_service
from app.services.data import batch_service, grid_service, health_service, notification_service, setup_service
from app.services.data import datasets as ds_mod
from app.services.data.common import error, month_bounds, utc_now
from app.services.data.files import MAX_BYTES

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/data", tags=["Data Management"], dependencies=[Depends(get_current_user)])


def data_tenant(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> dict:
    return tenant_service.resolve_authenticated_tenant(db=db, current_user=current_user)


def site_modules(tenant: dict, db: Session) -> dict:
    return module_license_service.enabled_modules(db, int(tenant["company_id"]), int(tenant["mine_id"]))


def _dataset_for_site(key: str, tenant: dict, db: Session):
    ds = ds_mod.get_dataset(key)
    if ds is None or ds not in ds_mod.enabled(site_modules(tenant, db)):
        raise error("dataset_unknown", f"{key} is not available for this site", 404)
    return ds


def _month(value: Optional[str]) -> date:
    if not value:
        return health_service.site_today(utc_now()).replace(day=1)
    try:
        return date.fromisoformat(f"{value[:7]}-01")
    except ValueError:
        raise error("month_invalid", "Use YYYY-MM")


class MappingRequest(BaseModel):
    mapping: dict[str, Optional[int]]
    options: Optional[dict] = None


class PublishRequest(BaseModel):
    accept_warnings: bool = False


class SourceUpdate(BaseModel):
    owner_name: Optional[str] = Field(default=None, max_length=255)
    owner_user_id: Optional[int] = None
    expected: Optional[Literal["daily", "monthly", "none"]] = None
    note: Optional[str] = Field(default=None, max_length=300)
    due_time: Optional[str] = Field(default=None, max_length=5)
    due_day: Optional[int] = None
    alert_enabled: Optional[bool] = None


class IssueUpdate(BaseModel):
    status: Optional[Literal["open", "accepted", "fixed", "ignored"]] = None
    owner_name: Optional[str] = Field(default=None, max_length=255)
    note: Optional[str] = Field(default=None, max_length=500)


# ------------------------------------------------------------
# Overview, sources
# ------------------------------------------------------------

@router.get("/overview")
def overview(
    month: Optional[str] = None,
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    return health_service.overview(db, tenant, site_modules(tenant, db), _month(month), utc_now())


MANAGER_ROLES = frozenset({ROLE_MINE_MANAGER, ROLE_GENERAL_MANAGER, ROLE_ADMINISTRATOR})


def is_manager(user) -> bool:
    return normalize_role(getattr(user, "role", "")) in MANAGER_ROLES


@router.get("/grid")
def grid(
    month: Optional[str] = None,
    last: Optional[int] = Query(default=None, ge=7, le=62),
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    """Every source, day by day (a month, or the last N days); monthly sources by month."""
    now = utc_now()
    if last:
        end = health_service.site_today(now)
        first = end - timedelta(days=last - 1)
    else:
        first, end = month_bounds(_month(month))
    return grid_service.grid(db, tenant, site_modules(tenant, db), first, end, now)


@router.get("/todo")
def todo(
    scope: Literal["site", "mine"] = "site",
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    """What to fix first, ranked; scope=mine keeps what the signed-in user owns."""
    return grid_service.todo(db, tenant, site_modules(tenant, db), utc_now(), user=current_user,
                             scope=scope, manager=is_manager(current_user))


@router.get("/my-work")
def my_work(
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    """The signed-in person's list: owned reports (Superintendent) or site decisions (managers)."""
    return grid_service.my_work(db, tenant, site_modules(tenant, db), utc_now(), user=current_user,
                                manager=is_manager(current_user))


class SetupMark(BaseModel):
    done: bool = True


@router.get("/setup")
def setup(
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    """The six first-day steps of a new site, worked out from its data."""
    return setup_service.setup(db, tenant, site_modules(tenant, db), utc_now())


@router.put("/setup/{step}")
def mark_setup_step(
    step: str,
    data: SetupMark,
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mine_management),
):
    setup_service.mark(db, tenant, step, data.done, current_user)
    return setup_service.setup(db, tenant, site_modules(tenant, db), utc_now())


@router.get("/datasets")
def datasets(
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    return [
        {"key": ds.key, "module": ds.module, "report_type": ds.report_type,
         "columns": [{"key": c.key, "unit": c.unit, "kind": c.kind, "min": c.min, "max": c.max} for c in ds.columns]}
        for ds in ds_mod.enabled(site_modules(tenant, db))
    ]


@router.get("/sources")
def sources(
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    now = utc_now()
    rows = health_service.ensure_sources(db, tenant, site_modules(tenant, db))
    return [health_service.serialize_source(db, tenant, row, now) for row in rows]


@router.get("/people")
def people(
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mine_management),
):
    """Who can own a source (Superintendents and above), for the owner picker."""
    return notification_service.people(db, tenant)


@router.get("/email-log")
def email_log(
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mine_management),
):
    return notification_service.email_log(db, tenant)


@router.patch("/sources/{source_id}")
def update_source(
    source_id: int,
    data: SourceUpdate,
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mine_management),
):
    row = health_service.update_source(db, tenant, source_id, data, current_user)
    return health_service.serialize_source(db, tenant, row, utc_now())


# ------------------------------------------------------------
# Imports
# ------------------------------------------------------------

@router.get("/imports")
def imports(
    dataset: Optional[str] = None,
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    return [batch_service.serialize_batch(db, b) for b in batch_service.list_batches(db, tenant, dataset)]


@router.post("/imports", status_code=201)
async def create_import(
    dataset: str = Form(...),
    file: UploadFile = File(...),
    sheet: Optional[str] = Form(default=None),
    header_row: Optional[int] = Form(default=None),
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    """Upload a file. `sheet` and `header_row` (1-based) are the person's choice when the file asked for one."""
    ds = _dataset_for_site(dataset, tenant, db)
    raw = await file.read(MAX_BYTES + 1)
    batch = batch_service.create_batch(db, tenant, ds.key, file.filename or "file", raw, current_user,
                                       sheet=sheet or None, header_row=header_row)
    return batch_service.serialize_batch(db, batch, detail=True)


@router.get("/imports/{batch_id}")
def get_import(
    batch_id: int,
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    return batch_service.serialize_batch(db, batch_service.get_batch(db, tenant, batch_id), detail=True)


@router.put("/imports/{batch_id}/mapping")
def set_mapping(
    batch_id: int,
    data: MappingRequest,
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    batch = batch_service.get_batch(db, tenant, batch_id)
    batch = batch_service.set_mapping(db, tenant, batch, data.mapping, data.options)
    return batch_service.serialize_batch(db, batch, detail=True)


@router.post("/imports/{batch_id}/check")
def check_import(
    batch_id: int,
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    batch = batch_service.get_batch(db, tenant, batch_id)
    batch_service.run_check(db, tenant, batch, utc_now())
    return batch_service.serialize_batch(db, batch, detail=True)


@router.post("/imports/{batch_id}/publish")
def publish_import(
    batch_id: int,
    data: PublishRequest,
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    batch = batch_service.get_batch(db, tenant, batch_id)
    counts = batch_service.publish(db, tenant, batch, current_user, utc_now(), accept_warnings=data.accept_warnings)
    return {**batch_service.serialize_batch(db, batch, detail=True), "result": counts}


@router.post("/imports/{batch_id}/undo")
def undo_import(
    batch_id: int,
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mine_management),
):
    batch = batch_service.get_batch(db, tenant, batch_id)
    counts = batch_service.undo(db, tenant, batch, current_user, utc_now())
    return {**batch_service.serialize_batch(db, batch, detail=True), "result": counts}


@router.post("/imports/{batch_id}/discard")
def discard_import(
    batch_id: int,
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    batch = batch_service.get_batch(db, tenant, batch_id)
    batch = batch_service.discard(db, tenant, batch, current_user, utc_now())
    return batch_service.serialize_batch(db, batch, detail=True)


@router.get("/templates/{dataset}.xlsx")
def template(
    dataset: str,
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    ds = _dataset_for_site(dataset, tenant, db)
    book = Workbook()
    sheet = book.active
    sheet.title = ds.report_type
    sheet.append([ds_mod.DATE_FIELD] + ds.column_keys)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    sheet.append(["01.11.2026"] + ["" for _ in ds.columns])
    buffer = io.BytesIO()
    book.save(buffer)
    return Response(
        content=buffer.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{ds.key.replace(".", "_")}_template.xlsx"'},
    )


# ------------------------------------------------------------
# Quality, history, reference data
# ------------------------------------------------------------

@router.get("/issues")
def issues(
    status: Optional[str] = Query(default="open"),
    dataset: Optional[str] = None,
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    wanted = None if status in (None, "", "all") else status
    return [batch_service.serialize_issue(i, b) for i, b in health_service.list_issues(db, tenant, wanted, dataset)]


@router.patch("/issues/{issue_id}")
def update_issue(
    issue_id: int,
    data: IssueUpdate,
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    issue = health_service.update_issue(db, tenant, issue_id, data, current_user, utc_now())
    return batch_service.serialize_issue(issue)


@router.get("/history")
def history(
    dataset: Optional[str] = None,
    date_from: Optional[date] = Query(default=None, alias="from"),
    date_to: Optional[date] = Query(default=None, alias="to"),
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    return health_service.history(db, tenant, dataset, date_from, date_to)


@router.get("/master-data")
def master_data(
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    return health_service.master_data(db, tenant, site_modules(tenant, db))


@router.get("/kpis")
def kpis(
    tenant: dict = Depends(data_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_report_uploader),
):
    return health_service.kpis(site_modules(tenant, db))
