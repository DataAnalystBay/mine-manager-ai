"""
Mine Dispatch Phase D4: 07 Shift report (approve, return, PDF, Excel,
email), handover notes, the checker's shift summary, alerts and the
morning email preview.
"""

from __future__ import annotations

import logging
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    require_dispatch_approver,
    require_dispatch_reader,
    require_dispatch_recorder,
    require_dispatcher,
)
from app.database import get_db
from app.models.user import User
from app.schemas.dispatch_records import HandoverNoteCreate, ReportApprove, ReportEmail, ReportReturn
from app.services.audit_log_service import log_audit
from app.services.dispatch import alert_service, notification_service, phone_service, report_service, shift_service
from app.services.dispatch.common import as_utc, iso, utc_now
from app.services.module_license_service import require_module


logger = logging.getLogger(__name__)

dispatch_tenant = require_module("dispatch")

router = APIRouter(prefix="/api/dispatch", tags=["Mine Dispatch · Report and alerts"])


def _audit(db: Session, user: User, action: str, entity_id, name: str, description: str) -> None:
    try:
        log_audit(
            db=db, company_id=user.company_id, actor_user=user, action=action, entity_type="DISPATCH_SHIFT_REPORT",
            entity_id=entity_id, entity_name=name, description=description,
        )
    except Exception:  # an audit failure must not undo a saved record
        logger.exception("Audit log failed for %s %s", action, entity_id)


def _shift(db: Session, tenant: dict, shift_id: int):
    row = shift_service.get_shift(db, tenant, shift_id)
    shift_service.refresh_status(row, utc_now())
    return row


# ------------------------------------------------------------
# 07 Shift report
# ------------------------------------------------------------

@router.get("/shifts/{shift_id}/report")
def read_report(
    shift_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_reader),
):
    shift = _shift(db, tenant, shift_id)
    data = report_service.view(db, tenant, shift, utc_now(), current_user)
    db.commit()
    return data


@router.post("/shifts/{shift_id}/report/approve")
def approve_report(
    shift_id: int,
    data: ReportApprove,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_reader),
):
    now = utc_now()
    shift = _shift(db, tenant, shift_id)
    row = report_service.approve(db, tenant, shift, current_user, now, data.confirmed)
    db.commit()
    totals = (row.snapshot or {}).get("totals", {})
    _audit(db, current_user, "APPROVE_DISPATCH_REPORT", row.id, f"Shift {shift.id}",
           f"Approved: {totals.get('trips')} trips, {totals.get('nominal_t')} t nominal")
    return report_service.view(db, tenant, shift, now, current_user)


@router.post("/shifts/{shift_id}/report/return")
def return_report(
    shift_id: int,
    data: ReportReturn,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_reader),
):
    now = utc_now()
    shift = _shift(db, tenant, shift_id)
    row = report_service.return_report(db, tenant, shift, current_user, now, data.reason)
    db.commit()
    _audit(db, current_user, "RETURN_DISPATCH_REPORT", row.id, f"Shift {shift.id}", data.reason)
    return report_service.view(db, tenant, shift, now, current_user)


@router.get("/shifts/{shift_id}/report.pdf")
def report_pdf(
    shift_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    shift = _shift(db, tenant, shift_id)
    content = report_service.pdf_bytes(db, tenant, shift, utc_now())
    return Response(content=content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{report_service.file_name(db, tenant, shift, "pdf")}"'})


@router.get("/shifts/{shift_id}/report.xlsx")
def report_xlsx(
    shift_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    shift = _shift(db, tenant, shift_id)
    content = report_service.xlsx_bytes(db, tenant, shift, utc_now())
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{report_service.file_name(db, tenant, shift, "xlsx")}"'},
    )


@router.post("/shifts/{shift_id}/report/email")
def email_report(
    shift_id: int,
    data: ReportEmail,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_approver),
):
    """Send the report (PDF attached) to the morning email's recipients; dry_run only shows it."""

    shift = _shift(db, tenant, shift_id)
    result = notification_service.send_report(db, tenant, shift, utc_now(), current_user, dry_run=data.dry_run)
    db.commit()
    if not data.dry_run:
        _audit(db, current_user, "EMAIL_DISPATCH_REPORT", shift.id, f"Shift {shift.id}",
               f"{result['status']} to {result['recipients']} recipients")
    return result


# ------------------------------------------------------------
# Handover notes, shift closes, the checker's summary
# ------------------------------------------------------------

@router.get("/shifts/{shift_id}/handover-notes")
def read_notes(
    shift_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    shift_service.get_shift(db, tenant, shift_id)
    return report_service.notes(db, tenant, shift_id)


@router.post("/shifts/{shift_id}/handover-notes", status_code=201)
def add_note(
    shift_id: int,
    data: HandoverNoteCreate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_recorder),
):
    shift = shift_service.get_shift(db, tenant, shift_id)
    row = report_service.add_note(db, tenant, shift, current_user, data.text, data.equipment_id)
    db.commit()
    return next(n for n in report_service.notes(db, tenant, shift_id) if n["id"] == row.id)


@router.get("/shifts/{shift_id}/closes")
def read_closes(
    shift_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    shift_service.get_shift(db, tenant, shift_id)
    return report_service.closes(db, tenant, shift_id)


@router.get("/phone/shift-summary")
def read_shift_summary(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_recorder),
):
    data = phone_service.shift_summary(db, tenant, current_user, utc_now())
    db.commit()
    return data


# ------------------------------------------------------------
# Alerts
# ------------------------------------------------------------

@router.get("/alerts")
def read_alerts(
    shift_id: Optional[int] = Query(None),
    status: Literal["open", "active", "acknowledged", "cleared", "all"] = Query("open"),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    """Re-checks the rules first, so the list is current even between scheduler runs."""

    alert_service.evaluate_quietly(db, tenant, utc_now())
    return alert_service.list_alerts(db, tenant, shift_id, status)


@router.post("/alerts/{alert_id}/ack")
def acknowledge_alert(
    alert_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatcher),
):
    row = alert_service.acknowledge(db, tenant, alert_id, current_user, utc_now())
    db.commit()
    return alert_service.serialize(row)


# ------------------------------------------------------------
# Morning email: preview and send log (no sending here)
# ------------------------------------------------------------

@router.get("/email/morning/preview")
def preview_morning(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_approver),
):
    """Today's morning email as it would go out now. Sends nothing."""

    now = utc_now()
    message = notification_service.morning_message(db, tenant, now)
    settings = report_service.ensure_settings(db, tenant)
    start, send_at, day = notification_service.morning_window(db, tenant, now)
    to = notification_service.recipients(db, tenant, report_service.email_roles(settings))
    db.rollback()  # building the preview may create shift rows; keep the database as it was
    return {
        "subject": message["subject"],
        "html": message["html"],
        "shifts": message["shifts"],
        "recipients": len(to),
        "roles": report_service.email_roles(settings),
        "enabled": settings.morning_email_enabled,
        "send_at": iso(send_at),
        "window_from": iso(start),
        "date": day,
        "due_now": as_utc(now) >= send_at,
    }


@router.get("/email/log")
def read_email_log(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_approver),
):
    return notification_service.email_log(db, tenant)
