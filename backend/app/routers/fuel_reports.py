"""
Fuel Phase 4 API: monthly report, morning email preview, sending and
email settings (Target Design board 12).
"""

import logging
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_administrator, require_mine_management
from app.database import get_db
from app.models.user import User
from app.routers.fuel_analysis import require_fuel_reader
from app.services.audit_log_service import log_audit
from app.services.fuel import notification_service, plan_service, report_service
from app.services.fuel.common import utc_now
from app.services.fuel.setup_service import get_settings
from app.services.graph_mail_service import mail_configured
from app.services.module_license_service import require_module

logger = logging.getLogger(__name__)

fuel_tenant = require_module("fuel")

router = APIRouter(
    prefix="/api/fuel",
    tags=["Fuel Management · Reports"],
    dependencies=[Depends(get_current_user)],
)


class SendRequest(BaseModel):
    kind: Literal["morning", "monthly", "test"]
    month: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}$")


class EmailSettingsUpdate(BaseModel):
    email_morning_enabled: Optional[bool] = None
    email_morning_time: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    email_monthly_enabled: Optional[bool] = None
    email_monthly_day: Optional[int] = Field(default=None, ge=1, le=28)
    email_alerts_enabled: Optional[bool] = None
    email_roles: Optional[list[str]] = None
    report_language: Optional[Literal["mn", "en"]] = None

    @field_validator("email_roles")
    @classmethod
    def known_roles(cls, value):
        if value is None:
            return value
        unknown = [r for r in value if r not in notification_service.ROLE_CHOICES]
        if unknown:
            raise ValueError(f"Unknown roles: {', '.join(unknown)}")
        return sorted(set(value))


def _audit(db: Session, user: User, action: str, description: str) -> None:
    try:
        log_audit(db=db, company_id=user.company_id, actor_user=user, action=action,
                  entity_type="FUEL_REPORT", entity_id=None, entity_name="Fuel report", description=description)
    except Exception:
        logger.exception("Audit log failed for %s", action)


def _month(db: Session, tenant: dict, month: Optional[str]) -> date:
    if month:
        return plan_service.parse_month(month)
    today = notification_service.local_today(db, tenant, utc_now())
    return today.replace(day=1)


def _lang(db: Session, tenant: dict, lang: Optional[str]) -> str:
    return report_service.lang_of(lang or get_settings(db, tenant).report_language)


@router.get("/reports/monthly")
def monthly_report(
    month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    lang: Optional[Literal["mn", "en"]] = Query(None),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_reader),
):
    return report_service.monthly_data(db, tenant, _month(db, tenant, month), utc_now(), _lang(db, tenant, lang))


@router.get("/reports/monthly.pdf")
def monthly_report_pdf(
    month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    lang: Optional[Literal["mn", "en"]] = Query(None),
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_fuel_reader),
):
    first = _month(db, tenant, month)
    pdf = report_service.monthly_pdf(db, tenant, first, utc_now(), _lang(db, tenant, lang))
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{report_service.pdf_filename(first)}"'},
    )


@router.get("/reports/morning-preview")
def morning_preview(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mine_management),
):
    message = report_service.morning_email(db, tenant, utc_now(), _lang(db, tenant, None))
    return {
        "subject": message["subject"],
        "html": message["html"],
        "text": message["text"],
        "recipients": len(notification_service.recipients(db, tenant)),
        "mail_configured": mail_configured(),
    }


@router.post("/reports/send")
def send_report(
    data: SendRequest,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mine_management),
):
    now = utc_now()
    if data.kind == "test":
        row = notification_service.send_test(db, tenant, now, current_user)
    elif data.kind == "morning":
        row = notification_service.send_morning(db, tenant, now, user=current_user)
    else:
        row = notification_service.send_monthly(db, tenant, now, _month(db, tenant, data.month), user=current_user)
    _audit(db, current_user, "SEND_FUEL_REPORT", f"{data.kind} {row.period_key}: {row.status} to {row.recipients}")
    if row.status == "skipped" and row.error and "not configured" in row.error:
        raise HTTPException(status_code=422, detail={"code": "email_not_configured", "message": row.error})
    if row.status == "skipped":
        raise HTTPException(status_code=422, detail={"code": "no_recipients", "message": row.error or "No recipients"})
    if row.status == "failed":
        raise HTTPException(status_code=502, detail={"code": "email_failed", "message": "The email could not be sent"})
    return notification_service.serialize_log(row)


@router.get("/email-settings")
def email_settings(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mine_management),
):
    return notification_service.settings_view(db, tenant)


@router.put("/email-settings")
def email_settings_update(
    data: EmailSettingsUpdate,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    view = notification_service.update_settings(db, tenant, data)
    _audit(db, current_user, "UPDATE_FUEL_EMAIL_SETTINGS", ", ".join(sorted(data.model_dump(exclude_unset=True))))
    return view


@router.get("/email-log")
def email_log(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mine_management),
):
    return [notification_service.serialize_log(row) for row in notification_service.email_log(db, tenant)]
