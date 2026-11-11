"""
Fuel email sending (Target Design board 12): who receives what, what is
due now, and a log so nothing goes out twice.

Run by `python -m app.scripts.fuel_notifications` every 15 minutes:
  - morning email on weekdays once the site's morning time has passed
  - monthly PDF on the configured day, for the previous month
  - an alert for each new high-priority case (not restricted)
"Send now" in the app uses the same functions and is logged as manual.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Callable, Optional

from sqlalchemy.orm import Session

from app.auth.dependencies import normalize_role
from app.models.auth_company import Company
from app.models.company import CompanySettings
from app.models.fuel import FuelAnomaly, FuelEmailLog
from app.models.mine import MineSettings
from app.models.module_license import MineModule
from app.models.user import User
from app.services.fuel import report_service
from app.services.fuel.common import as_utc, local_date, site_zone, user_name
from app.services.fuel.setup_service import get_settings
from app.services.graph_mail_service import MailNotConfigured, send_graph_mail

logger = logging.getLogger(__name__)

DEFAULT_ROLES = ["General Manager", "Mine Manager"]
ROLE_CHOICES = ["Administrator", "General Manager", "Mine Manager", "Superintendent", "Viewer"]
PDF_MIME = "application/pdf"


def roles_of(settings) -> list[str]:
    roles = settings.email_roles if settings.email_roles is not None else DEFAULT_ROLES
    return [r for r in roles if r in ROLE_CHOICES]


def recipients(db: Session, tenant: dict, roles: Optional[list[str]] = None) -> list[str]:
    """Active users of the mine's company whose role is chosen, with an email."""

    company = db.query(CompanySettings).filter(CompanySettings.id == tenant["company_id"]).first()
    mine = db.query(MineSettings).filter(MineSettings.id == tenant["mine_id"]).first()
    if company is None or mine is None:
        return []
    auth_ids = [
        c.id
        for c in db.query(Company).filter(Company.company_name == company.company_name, Company.mine_name == mine.mine_name)
        if c.is_active is not False
    ]
    if not auth_ids:
        return []
    wanted = {normalize_role(r) for r in (roles if roles is not None else roles_of(get_settings(db, tenant)))}
    out = []
    for user in db.query(User).filter(User.company_id.in_(auth_ids)).all():
        if user.is_active and user.email and normalize_role(user.role) in wanted:
            out.append(user.email)
    return sorted(set(out))


def _logged(db: Session, tenant: dict, kind: str, period_key: str) -> bool:
    return (
        db.query(FuelEmailLog)
        .filter(
            FuelEmailLog.company_id == tenant["company_id"],
            FuelEmailLog.mine_id == tenant["mine_id"],
            FuelEmailLog.kind == kind,
            FuelEmailLog.period_key == period_key,
            FuelEmailLog.automatic.is_(True),
            FuelEmailLog.status == "sent",
        )
        .first()
        is not None
    )


def _log(db: Session, tenant: dict, kind: str, period_key: str, now: datetime, status: str,
         count: int = 0, error: Optional[str] = None, user=None) -> FuelEmailLog:
    row = FuelEmailLog(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        kind=kind,
        period_key=period_key,
        automatic=user is None,
        recipients=count,
        status=status,
        error=(error or None) and error[:500],
        sent_by_name=user_name(user) if user is not None else None,
        sent_at=now,
    )
    db.add(row)
    db.commit()
    return row


def _deliver(db, tenant, kind, period_key, now, to, message, attachments=(), user=None, sender=send_graph_mail) -> FuelEmailLog:
    if not to:
        return _log(db, tenant, kind, period_key, now, "skipped", 0, "no recipients", user)
    try:
        sender(to, message["subject"], message["html"], attachments)
    except MailNotConfigured as exc:
        return _log(db, tenant, kind, period_key, now, "skipped", len(to), str(exc), user)
    except Exception as exc:  # logged, retried on the next run
        logger.exception("Fuel %s email failed", kind)
        return _log(db, tenant, kind, period_key, now, "failed", len(to), str(exc), user)
    return _log(db, tenant, kind, period_key, now, "sent", len(to), None, user)


# ------------------------------------------------------------
# Sending
# ------------------------------------------------------------

def send_morning(db, tenant, now, *, to=None, user=None, sender=send_graph_mail) -> FuelEmailLog:
    settings = get_settings(db, tenant)
    lang = report_service.lang_of(settings.report_language)
    message = report_service.morning_email(db, tenant, now, lang)
    to = to if to is not None else recipients(db, tenant)
    return _deliver(db, tenant, "morning", message["date"].isoformat(), now, to, message, (), user, sender)


def send_monthly(db, tenant, now, month: date, *, to=None, user=None, sender=send_graph_mail) -> FuelEmailLog:
    settings = get_settings(db, tenant)
    lang = report_service.lang_of(settings.report_language)
    first = month.replace(day=1)
    pdf = report_service.monthly_pdf(db, tenant, first, now, lang)
    message = report_service.monthly_email(first, lang)
    to = to if to is not None else recipients(db, tenant)
    return _deliver(db, tenant, "monthly", first.isoformat()[:7], now, to, message,
                    [(report_service.pdf_filename(first), pdf, PDF_MIME)], user, sender)


def send_test(db, tenant, now, user, *, sender=send_graph_mail) -> FuelEmailLog:
    """The morning email, sent only to the person who asked."""

    settings = get_settings(db, tenant)
    lang = report_service.lang_of(settings.report_language)
    message = report_service.morning_email(db, tenant, now, lang)
    to = [user.email] if getattr(user, "email", None) else []
    return _deliver(db, tenant, "test", as_utc(now).isoformat()[:16], now, to, message, (), user, sender)


def due(db: Session, tenant: dict, now: datetime) -> list[tuple[str, str]]:
    """What should go out now: [(kind, period_key)]."""

    settings = get_settings(db, tenant)
    zone = site_zone(settings.timezone)
    local = as_utc(now).astimezone(zone)
    today = local.date()
    out: list[tuple[str, str]] = []

    if settings.email_morning_enabled and today.weekday() < 5:
        hour, minute = (int(part) for part in (settings.email_morning_time or "07:30").split(":"))
        if (local.hour, local.minute) >= (hour, minute) and not _logged(db, tenant, "morning", today.isoformat()):
            out.append(("morning", today.isoformat()))

    if settings.email_monthly_enabled and today.day >= int(settings.email_monthly_day or 2):
        previous = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
        key = previous.isoformat()[:7]
        if not _logged(db, tenant, "monthly", key):
            out.append(("monthly", key))

    if settings.email_alerts_enabled:
        since = as_utc(now) - timedelta(days=2)
        for anomaly in db.query(FuelAnomaly).filter(
            FuelAnomaly.company_id == tenant["company_id"],
            FuelAnomaly.mine_id == tenant["mine_id"],
            FuelAnomaly.severity == "high",
            FuelAnomaly.status != "closed",
            FuelAnomaly.visibility != "restricted",
            FuelAnomaly.detected_at >= since,
        ):
            if not _logged(db, tenant, "alert", str(anomaly.id)):
                out.append(("alert", str(anomaly.id)))
    return out


def run_tenant(db: Session, tenant: dict, now: datetime, *, dry_run: bool = False,
               sender: Callable = send_graph_mail) -> list[dict]:
    """Send everything due for one mine. Returns what was (or would be) sent."""

    from app.services.fuel import anomaly_service

    anomaly_service.detect_if_stale(db, tenant, now)
    results = []
    to = recipients(db, tenant)
    lang = report_service.lang_of(get_settings(db, tenant).report_language)
    for kind, key in due(db, tenant, now):
        entry = {"kind": kind, "period_key": key, "recipients": len(to)}
        if dry_run:
            results.append({**entry, "status": "dry_run"})
            continue
        if kind == "morning":
            row = send_morning(db, tenant, now, to=to, sender=sender)
        elif kind == "monthly":
            row = send_monthly(db, tenant, now, date.fromisoformat(f"{key}-01"), to=to, sender=sender)
        else:
            anomaly = db.query(FuelAnomaly).filter(FuelAnomaly.id == int(key)).first()
            row = _deliver(db, tenant, "alert", key, now, to, report_service.alert_email(anomaly, lang), (), None, sender)
        results.append({**entry, "status": row.status, "error": row.error})
    return results


def fuel_tenants(db: Session) -> list[dict]:
    rows = db.query(MineModule).filter(MineModule.module_key == "fuel", MineModule.status == "active").all()
    return [{"company_id": r.company_id, "mine_id": r.mine_id} for r in rows]


def email_log(db: Session, tenant: dict, limit: int = 20) -> list[FuelEmailLog]:
    return (
        db.query(FuelEmailLog)
        .filter(FuelEmailLog.company_id == tenant["company_id"], FuelEmailLog.mine_id == tenant["mine_id"])
        .order_by(FuelEmailLog.sent_at.desc(), FuelEmailLog.id.desc())
        .limit(limit)
        .all()
    )


def serialize_log(row: FuelEmailLog) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "period_key": row.period_key,
        "automatic": row.automatic,
        "recipients": row.recipients,
        "status": row.status,
        "error": row.error,
        "sent_by_name": row.sent_by_name,
        "sent_at": as_utc(row.sent_at),
    }


def settings_view(db: Session, tenant: dict) -> dict:
    settings = get_settings(db, tenant)
    from app.services.graph_mail_service import mail_configured

    return {
        "email_morning_enabled": bool(settings.email_morning_enabled),
        "email_morning_time": settings.email_morning_time or "07:30",
        "email_monthly_enabled": bool(settings.email_monthly_enabled),
        "email_monthly_day": int(settings.email_monthly_day or 2),
        "email_alerts_enabled": bool(settings.email_alerts_enabled),
        "email_roles": roles_of(settings),
        "report_language": report_service.lang_of(settings.report_language),
        "role_choices": ROLE_CHOICES,
        "recipients": len(recipients(db, tenant)),
        "mail_configured": mail_configured(),
    }


def update_settings(db: Session, tenant: dict, data) -> dict:
    settings = get_settings(db, tenant)
    if settings.id is None:  # defaults that were never saved: store them first
        db.add(settings)
    values = data.model_dump(exclude_unset=True)
    for key, value in values.items():
        setattr(settings, key, value)
    db.commit()
    return settings_view(db, tenant)


def local_today(db: Session, tenant: dict, now: datetime) -> date:
    return local_date(now, site_zone(get_settings(db, tenant).timezone))
