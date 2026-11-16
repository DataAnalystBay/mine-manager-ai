"""
Imports for Data Management: upload -> match columns -> check -> publish,
with undo.

* The file is kept as received (Bronze) in data_batches.
* What the checks find is stored as data_issues, row by row.
* Publishing writes the trusted table (Gold) and keeps the values each day
  had before in data_record_versions, so every change can be seen and
  undone. Undo refuses a day that someone changed again afterwards.
* Column matches people confirm are remembered for the next file with the
  same header row; so are the sheet and header row they chose.
* A file whose columns fit another report clearly better says so
  (options.looks_like) before anything is checked.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import date, datetime
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.data_management import DataBatch, DataIssue, DataRecordVersion
from app.services.audit_log_service import log_audit
from app.services.data import checks, files
from app.services.data import datasets as ds_mod
from app.services.data.common import as_utc, error, iso, site_today, user_name
from app.services.data.datasets import DATE_FIELD, Dataset

logger = logging.getLogger(__name__)

PREVIEW_ROWS = 10
OPEN_BATCH = ("draft", "checked")


def _scope(tenant: dict) -> dict:
    return {"company_id": int(tenant["company_id"]), "mine_id": int(tenant["mine_id"])}


def _dataset(key: str) -> Dataset:
    ds = ds_mod.get_dataset(key)
    if ds is None:
        raise error("dataset_unknown", f"Unknown dataset {key}", 404)
    return ds


def get_batch(db: Session, tenant: dict, batch_id: int) -> DataBatch:
    row = db.query(DataBatch).filter_by(**_scope(tenant), id=batch_id).first()
    if row is None:
        raise error("batch_missing", "Import not found", 404)
    return row


# ------------------------------------------------------------
# Upload and column matching
# ------------------------------------------------------------

def _remembered(db: Session, tenant: dict, dataset: str, columns: list[str]) -> Optional[DataBatch]:
    """The last published import of this dataset with the same header row."""

    candidates = (
        db.query(DataBatch)
        .filter_by(**_scope(tenant), dataset=dataset, status="published")
        .order_by(DataBatch.published_at.desc(), DataBatch.id.desc())
        .limit(20)
        .all()
    )
    return next((b for b in candidates if list(b.columns or []) == list(columns) and b.mapping), None)


LAYOUT_KEYS = ("sheets", "sheet", "header_row", "ask_sheet", "ask_header", "top", "layout_confirmed", "layout_from", "looks_like")


def _remembered_layout(db: Session, tenant: dict, ds: Dataset, filename: str, raw: bytes,
                       table: files.Table) -> tuple[Optional[DataBatch], Optional[files.Table]]:
    """The sheet and header row someone confirmed for an earlier file with the same sheets and header row."""

    names = [s["name"] for s in table.sheets]
    candidates = (
        db.query(DataBatch)
        .filter_by(**_scope(tenant), dataset=ds.key, status="published")
        .order_by(DataBatch.published_at.desc(), DataBatch.id.desc())
        .limit(20)
        .all()
    )
    for previous in candidates:
        opts = previous.options or {}
        if not opts.get("layout_confirmed") or [s.get("name") for s in opts.get("sheets") or []] != names:
            continue
        try:
            again = files.read_sheet(filename, raw, sheet=opts.get("sheet"), header_row=opts.get("header_row"), fields=ds_mod.fields(ds))
        except HTTPException:
            continue
        if again.columns == list(previous.columns or []):
            return previous, again
    return None, None


def _matched(ds: Dataset, columns: list[str]) -> list[int]:
    mapping = files.suggest_mapping(ds_mod.fields(ds), columns)
    return [index for key, index in mapping.items() if index is not None and key != DATE_FIELD]


def looks_like(ds: Dataset, columns: list[str]) -> Optional[dict]:
    """Another report of the same module whose columns fit clearly better, if any."""

    own = len(_matched(ds, columns))
    if own * 2 >= len(ds.columns):
        return None
    best = None
    for other in ds_mod.DATASETS.values():
        if other.key == ds.key or other.module != ds.module:
            continue
        hits = _matched(other, columns)
        if len(hits) >= 2 and len(hits) > own and (best is None or len(hits) > len(best[1])):
            best = (other, hits)
    if best is None:
        return None
    return {"dataset": best[0].key, "columns": [columns[i] for i in sorted(best[1])]}


def create_batch(db: Session, tenant: dict, dataset: str, filename: str, raw: bytes, user,
                 channel: str = "wizard", *, sheet: Optional[str] = None, header_row: Optional[int] = None) -> DataBatch:
    ds = _dataset(dataset)
    table = files.read_sheet(filename, raw, sheet=sheet, header_row=header_row, fields=ds_mod.fields(ds))
    chosen = sheet is not None or header_row is not None
    layout_from = None
    if not chosen and (table.ask_sheet or table.ask_header):
        previous_layout, again = _remembered_layout(db, tenant, ds, filename, raw, table)
        if previous_layout is not None:
            table, layout_from = again, previous_layout.id
            table.ask_sheet = table.ask_header = False
    columns, rows = table.columns, table.rows
    previous = _remembered(db, tenant, ds.key, columns)
    if previous is not None:
        mapping = dict(previous.mapping)
        options = {k: v for k, v in (previous.options or {}).items() if k not in LAYOUT_KEYS}
        options["remembered_from"] = previous.id
    else:
        mapping = files.suggest_mapping(ds_mod.fields(ds), columns)
        options = {"date_format": "DD.MM.YYYY"}
    options.update(
        sheets=table.sheets,
        sheet=table.sheet,
        header_row=table.header_row,
        ask_sheet=table.ask_sheet,
        ask_header=table.ask_header,
        top=table.top if (table.ask_sheet or table.ask_header) else [],
        layout_confirmed=bool((chosen or layout_from) and not table.ask_sheet and not table.ask_header),
    )
    if layout_from:
        options["layout_from"] = layout_from
    if previous is None:
        other = looks_like(ds, columns)
        if other:
            options["looks_like"] = other
    batch = DataBatch(
        **_scope(tenant),
        dataset=ds.key,
        channel=channel,
        filename=(filename or "file")[:255],
        file_hash=hashlib.sha256(raw).hexdigest(),
        status="draft",
        columns=columns,
        rows=rows,
        mapping=mapping,
        options=options,
        created_by_user_id=getattr(user, "id", None),
        created_by_name=user_name(user),
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return batch


def set_mapping(db: Session, tenant: dict, batch: DataBatch, mapping: dict, options: Optional[dict]) -> DataBatch:
    if batch.status not in OPEN_BATCH:
        raise error("batch_closed", "This import is already published or closed", 409)
    ds = _dataset(batch.dataset)
    allowed = [DATE_FIELD] + ds.column_keys
    width = len(batch.columns or [])
    clean = {}
    for key in allowed:
        value = mapping.get(key)
        if value is None or value == "":
            clean[key] = None
            continue
        try:
            index = int(value)
        except (TypeError, ValueError):
            raise error("mapping_invalid", f"Column for {key} is not valid")
        if not 0 <= index < width:
            raise error("mapping_invalid", f"Column for {key} is not in the file")
        clean[key] = index
    batch.mapping = clean
    merged = dict(batch.options or {})
    if options and options.get("date_format") in checks.DATE_FORMATS:
        merged["date_format"] = options["date_format"]
    if options and options.get("confirm_layout"):
        # The suggested sheet and header row are right: remember them for the next file.
        merged.update(ask_sheet=False, ask_header=False, top=[], layout_confirmed=True)
    batch.options = merged
    batch.status = "draft"
    db.query(DataIssue).filter_by(batch_id=batch.id).delete()
    db.commit()
    db.refresh(batch)
    return batch


# ------------------------------------------------------------
# Checking
# ------------------------------------------------------------

def _same_file(db: Session, tenant: dict, batch: DataBatch) -> Optional[dict]:
    earlier = (
        db.query(DataBatch)
        .filter(
            DataBatch.company_id == batch.company_id,
            DataBatch.mine_id == batch.mine_id,
            DataBatch.dataset == batch.dataset,
            DataBatch.file_hash == batch.file_hash,
            DataBatch.status == "published",
            DataBatch.id != batch.id,
        )
        .order_by(DataBatch.published_at.desc())
        .first()
    )
    if earlier is None:
        return None
    return {"batch_id": earlier.id, "filename": earlier.filename, "published_at": iso(earlier.published_at)}


def run_check(db: Session, tenant: dict, batch: DataBatch, now: datetime) -> checks.CheckResult:
    if batch.status not in OPEN_BATCH:
        raise error("batch_closed", "This import is already published or closed", 409)
    ds = _dataset(batch.dataset)
    result = checks.check(
        db, tenant, ds, batch.rows or [], batch.mapping or {}, batch.options,
        today=site_today(now), same_file_batch=_same_file(db, tenant, batch),
    )
    db.query(DataIssue).filter_by(batch_id=batch.id).delete()
    for finding in result.findings:
        db.add(DataIssue(
            **_scope(tenant),
            dataset=ds.key,
            batch_id=batch.id,
            record_date=finding.day,
            row_number=finding.row,
            field=finding.field,
            rule=finding.rule,
            severity=finding.severity,
            params=_json(finding.params),
            status="open",
        ))
    batch.summary = result.summary(len(batch.rows or []))
    batch.status = "checked"
    batch.checked_at = now
    db.commit()
    db.refresh(batch)
    return result


def _json(value):
    if isinstance(value, dict):
        return {k: _json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json(v) for v in value]
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


# ------------------------------------------------------------
# Publishing and undo
# ------------------------------------------------------------

def log_upload(db: Session, tenant: dict, report_type: str, filename: str, user, status: str) -> None:
    """A line in the old Upload history (public.upload_logs); not committed here."""

    db.execute(
        text(
            "INSERT INTO public.upload_logs (report_type, file_name, uploaded_by, status, company_id, mine_id) "
            "VALUES (:report_type, :file_name, :uploaded_by, :status, :company_id, :mine_id)"
        ),
        {"report_type": report_type, "file_name": filename, "uploaded_by": user_name(user) or "User",
         "status": status, **_scope(tenant)},
    )


def _upload_log(db: Session, tenant: dict, ds: Dataset, batch: DataBatch, user, status: str) -> None:
    log_upload(db, tenant, ds.report_type, batch.filename, user, status)


def _audit(db: Session, user, action: str, batch: DataBatch, description: str) -> None:
    try:
        log_audit(db=db, company_id=getattr(user, "company_id", None), actor_user=user, action=action,
                  entity_type="DATA_BATCH", entity_id=batch.id, entity_name=batch.filename, description=description)
    except Exception:  # the audit log must not undo a publish
        db.rollback()
        logger.exception("Audit log failed for %s", action)


def publish(db: Session, tenant: dict, batch: DataBatch, user, now: datetime, accept_warnings: bool = False) -> dict:
    ds = _dataset(batch.dataset)
    # Checked again now: the trusted table may have changed since.
    result = run_check(db, tenant, batch, now)
    if result.errors:
        raise error("has_errors", "Fix the errors before publishing", 422, errors=len(result.errors))
    if result.warnings and not accept_warnings:
        raise error("warnings_not_accepted", "Accept the warnings to publish", 409, warnings=len(result.warnings))

    name = user_name(user)
    inserted = updated = 0
    try:
        for record in result.records:
            if record.change == "unchanged":
                continue
            ds_mod.write_day(db, tenant, ds, record.day, record.values)
            db.add(DataRecordVersion(
                **_scope(tenant), dataset=ds.key, record_date=record.day, batch_id=batch.id,
                action="created" if record.change == "new" else "updated",
                old_values=record.old, new_values=record.values, changed_by_name=name,
                changed_at=as_utc(now), reason=f"Import {batch.filename}",
            ))
            if record.change == "new":
                inserted += 1
            else:
                updated += 1
        published_days = [r.day for r in result.records]
        db.query(DataIssue).filter_by(batch_id=batch.id, severity="warning").update(
            {"status": "accepted", "resolved_by_name": name, "resolved_at": now}, synchronize_session=False)
        # Errors left in other, unpublished files for these days are now fixed.
        if published_days:
            db.query(DataIssue).filter(
                DataIssue.company_id == batch.company_id, DataIssue.mine_id == batch.mine_id,
                DataIssue.dataset == ds.key, DataIssue.batch_id != batch.id, DataIssue.status == "open",
                DataIssue.record_date.in_(published_days),
            ).update({"status": "fixed", "resolved_by_name": name, "resolved_at": now}, synchronize_session=False)
        batch.status = "published"
        batch.published_at = now
        batch.published_by_name = name
        batch.summary = {**(batch.summary or {}), "inserted": inserted, "updated": updated}
        _upload_log(db, tenant, ds, batch, user, "Success")
        db.commit()
    except Exception:
        db.rollback()
        raise
    _audit(db, user, "PUBLISH_DATA_BATCH", batch,
           f"{ds.report_type}: {inserted} new and {updated} changed days from {batch.filename}")
    db.refresh(batch)
    return {"inserted": inserted, "updated": updated, "unchanged": sum(1 for r in result.records if r.change == "unchanged")}


def undo(db: Session, tenant: dict, batch: DataBatch, user, now: datetime) -> dict:
    if batch.status != "published":
        raise error("not_published", "Only a published import can be undone", 409)
    ds = _dataset(batch.dataset)
    versions = (
        db.query(DataRecordVersion)
        .filter_by(**_scope(tenant), batch_id=batch.id)
        .filter(DataRecordVersion.action.in_(("created", "updated")))
        .order_by(DataRecordVersion.record_date)
        .all()
    )
    current = ds_mod.read_days(db, tenant, ds, [v.record_date for v in versions])
    changed_later = [v.record_date.isoformat() for v in versions
                     if not ds_mod.same_values(ds, current.get(v.record_date), v.new_values)]
    if changed_later:
        raise error("changed_later", "Some days were changed again after this import", 409, days=changed_later)

    name = user_name(user)
    restored = removed = 0
    try:
        for version in versions:
            if version.action == "created":
                ds_mod.delete_day(db, tenant, ds, version.record_date)
                action, new_values = "removed", None
                removed += 1
            else:
                ds_mod.write_day(db, tenant, ds, version.record_date, version.old_values or {})
                action, new_values = "restored", version.old_values
                restored += 1
            db.add(DataRecordVersion(
                **_scope(tenant), dataset=ds.key, record_date=version.record_date, batch_id=batch.id,
                action=action, old_values=version.new_values, new_values=new_values, changed_by_name=name,
                changed_at=as_utc(now), reason=f"Undo of import {batch.filename}",
            ))
        batch.status = "undone"
        batch.undone_at = now
        batch.undone_by_name = name
        _upload_log(db, tenant, ds, batch, user, "Undone")
        db.commit()
    except Exception:
        db.rollback()
        raise
    _audit(db, user, "UNDO_DATA_BATCH", batch, f"{ds.report_type}: {restored} days restored, {removed} removed")
    db.refresh(batch)
    return {"restored": restored, "removed": removed}


def discard(db: Session, tenant: dict, batch: DataBatch, user, now: datetime) -> DataBatch:
    if batch.status not in OPEN_BATCH:
        raise error("batch_closed", "This import is already published or closed", 409)
    batch.status = "discarded"
    db.query(DataIssue).filter_by(batch_id=batch.id, status="open").update(
        {"status": "ignored", "resolved_by_name": user_name(user), "resolved_at": now}, synchronize_session=False)
    db.commit()
    db.refresh(batch)
    return batch


# ------------------------------------------------------------
# The old one-step Upload (POST /upload/<report>)
# ------------------------------------------------------------

def _issue_text(issue: DataIssue) -> str:
    where = f"row {issue.row_number}" if issue.row_number else "file"
    what = issue.rule.replace("_", " ")
    return f"{where} {issue.field}: {what}" if issue.field else f"{where}: {what}"


def upload_one_step(db: Session, tenant: dict, report_type: str, filename: str, raw: bytes, user, now: datetime) -> dict:
    """Check and publish in one go, as the old Upload page expects, but
    with the file kept, the old values kept and undo available."""

    ds = ds_mod.DATASET_BY_REPORT_TYPE[report_type.lower()]
    batch = create_batch(db, tenant, ds.key, filename, raw, user, channel="upload")
    result = run_check(db, tenant, batch, now)
    if result.errors:
        issues = db.query(DataIssue).filter_by(batch_id=batch.id, severity="error").order_by(DataIssue.id).all()
        shown = "; ".join(_issue_text(i) for i in issues[:5])
        more = f" (+{len(issues) - 5} more)" if len(issues) > 5 else ""
        raise error("has_errors", f"The {ds.report_type} file was not uploaded: {shown}{more}. "
                    "Data Management > Imports shows every problem.", 400, batch_id=batch.id)
    counts = publish(db, tenant, batch, user, now, accept_warnings=True)
    return {
        "batch_id": batch.id,
        "processed_rows": len(batch.rows or []),
        "inserted_rows": counts["inserted"],
        "updated_rows": counts["updated"],
        "unchanged_rows": counts["unchanged"],
    }


# ------------------------------------------------------------
# Reading
# ------------------------------------------------------------

def list_batches(db: Session, tenant: dict, dataset: Optional[str] = None, limit: int = 30) -> list[DataBatch]:
    query = db.query(DataBatch).filter_by(**_scope(tenant))
    if dataset:
        query = query.filter(DataBatch.dataset == dataset)
    return query.order_by(DataBatch.created_at.desc(), DataBatch.id.desc()).limit(limit).all()


def serialize_issue(issue: DataIssue, batch: Optional[DataBatch] = None) -> dict:
    return {
        "id": issue.id,
        "dataset": issue.dataset,
        "batch_id": issue.batch_id,
        "batch_filename": batch.filename if batch else None,
        "batch_status": batch.status if batch else None,
        "record_date": iso(issue.record_date),
        "row_number": issue.row_number,
        "field": issue.field,
        "rule": issue.rule,
        "severity": issue.severity,
        "params": issue.params or {},
        "status": issue.status,
        "owner_name": issue.owner_name,
        "note": issue.note,
        "resolved_by_name": issue.resolved_by_name,
        "resolved_at": iso(issue.resolved_at),
        "created_at": iso(issue.created_at),
    }


def serialize_batch(db: Session, batch: DataBatch, detail: bool = False) -> dict:
    out = {
        "id": batch.id,
        "dataset": batch.dataset,
        "channel": batch.channel,
        "filename": batch.filename,
        "status": batch.status,
        "summary": batch.summary or {},
        "created_by_name": batch.created_by_name,
        "created_at": iso(batch.created_at),
        "checked_at": iso(batch.checked_at),
        "published_at": iso(batch.published_at),
        "published_by_name": batch.published_by_name,
        "undone_at": iso(batch.undone_at),
        "undone_by_name": batch.undone_by_name,
    }
    if detail:
        ds = ds_mod.get_dataset(batch.dataset)
        issues = db.query(DataIssue).filter_by(batch_id=batch.id).order_by(DataIssue.severity, DataIssue.row_number, DataIssue.id).all()
        out.update(
            columns=batch.columns or [],
            preview=(batch.rows or [])[:PREVIEW_ROWS],
            mapping=batch.mapping or {},
            options=batch.options or {},
            fields=[{"key": DATE_FIELD, "unit": "", "kind": "date"}]
            + [{"key": c.key, "unit": c.unit, "kind": c.kind} for c in ds.columns] if ds else [],
            issues=[serialize_issue(i, batch) for i in issues],
        )
    return out
