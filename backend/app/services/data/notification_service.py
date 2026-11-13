"""
Late-report emails for Data Management (v2; part of the Essential tier).

app/scripts/data_notifications.py runs this every minute. For every
source that is late (its due time has passed without the report), whose
email is switched on and whose owner is a user with an email address,
one email goes to that owner for that late report. Repeats, escalation
to the Mine Manager and in-app notices are Phase 2.

Every attempt is written to data_email_log. A sent or skipped attempt is
never repeated for the same report; a failed one is tried again on the
next run. Without the MS_GRAPH_* settings nothing is sent and the
attempt is logged as skipped. A dry run sends and writes nothing.
Uses the shared Microsoft Graph sender (app/services/graph_mail_service.py).
"""

from __future__ import annotations

import html
import logging
import os
from datetime import datetime
from typing import Callable, Optional

from sqlalchemy.orm import Session

from app.auth.dependencies import (
    ROLE_ADMINISTRATOR,
    ROLE_GENERAL_MANAGER,
    ROLE_MINE_MANAGER,
    ROLE_SUPERINTENDENT,
    normalize_role,
)
from app.models.auth_company import Company
from app.models.company import CompanySettings
from app.models.data_management import DataEmailLog, DataSource
from app.models.mine import MineSettings
from app.models.user import User
from app.services import module_license_service
from app.services.data import health_service
from app.services.data.common import SITE_ZONE, as_utc, iso
from app.services.graph_mail_service import MailNotConfigured, send_graph_mail

logger = logging.getLogger(__name__)

OWNER_ROLES = frozenset({ROLE_SUPERINTENDENT, ROLE_MINE_MANAGER, ROLE_GENERAL_MANAGER, ROLE_ADMINISTRATOR})

# Source names for the email (Mongolian first: the product's default language).
NAMES = {
    "core.production": ("Олборлолтын тайлан", "Production report"),
    "core.fleet": ("Техникийн тайлан", "Fleet report"),
    "core.plant": ("Үйлдвэрийн тайлан", "Plant report"),
    "core.safety": ("ХАБ-ын тайлан", "Safety report"),
    "fuel.fills": ("Түлш олголт", "Fuel fills"),
    "fuel.dips": ("Савны хэмжилт", "Tank dips"),
    "fuel.imports": ("Түлшний Excel импорт", "Fuel Excel imports"),
    "fuel.feed": ("Түлшний өгөгдлийн холболт", "Fuel data feed"),
    "fuel.wialon": ("Wialon телематик", "Wialon telematics"),
    "dispatch.trips": ("Диспетчерийн рейс", "Dispatch trips"),
    "dispatch.delays": ("Диспетчерийн саатал", "Dispatch delays"),
    "dispatch.imports": ("Диспетчерийн Excel импорт", "Dispatch Excel imports"),
}


# ------------------------------------------------------------
# People of a site
# ------------------------------------------------------------

def site_users(db: Session, tenant: dict) -> list[User]:
    """Active users of the mine's company (users belong to the auth company of that mine)."""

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
    users = db.query(User).filter(User.company_id.in_(auth_ids)).order_by(User.full_name).all()
    return [u for u in users if u.is_active is not False]


def people(db: Session, tenant: dict) -> list[dict]:
    """Who can own a source: Superintendents and above, with whether they can get email."""

    return [
        {"id": u.id, "name": u.full_name, "role": normalize_role(u.role), "has_email": bool(u.email)}
        for u in site_users(db, tenant)
        if normalize_role(u.role) in OWNER_ROLES
    ]


def owner_email(db: Session, tenant: dict, row: DataSource) -> Optional[str]:
    if not row.owner_user_id:
        return None
    for user in site_users(db, tenant):
        if user.id == row.owner_user_id:
            return user.email or None
    return None


# ------------------------------------------------------------
# The message
# ------------------------------------------------------------

def _link(key: str) -> Optional[str]:
    base = os.getenv("APP_BASE_URL", "").strip().rstrip("/")
    if not base:
        return None
    dataset = key if key.startswith("core.") else ""
    return f"{base}/app/data/imports" + (f"?dataset={dataset}" if dataset else "")


def _period_label(period: str) -> str:
    if len(period) == 7:  # YYYY-MM
        year, month = period.split("-")
        return f"{year} оны {int(month)}-р сар"
    return f"{period[5:7]}.{period[8:10]}"


def late_message(row: DataSource, state: dict) -> dict:
    mn, en = NAMES.get(row.key, (row.key, row.key))
    period = state["period"]
    label = _period_label(period)
    due_at = state.get("due_at")
    due_text = due_at.strftime("%m.%d %H:%M") if isinstance(due_at, datetime) else ""
    subject = f"{mn} хугацаандаа ирээгүй · {label}"
    link = _link(row.key)
    body = [
        f"<p><strong>{html.escape(mn)}</strong> ({html.escape(label)}) хугацаандаа ирээгүй байна."
        + (f" Ирэх хугацаа: {html.escape(due_text)}." if due_text else "") + "</p>",
        "<p>Тайлангаа Өгөгдлийн удирдлага › Импорт хуудсанд оруулна уу. Шалгаж, нийтлэх хүртэл самбарын тоо өөрчлөгдөхгүй.</p>",
    ]
    if link:
        body.append(f'<p><a href="{html.escape(link)}">Импорт хуудсыг нээх</a></p>')
    body.append(f'<p style="color:#616161">{html.escape(en)} for {html.escape(period)} has not arrived'
                + (f" (due {html.escape(due_text)})" if due_text else "") + ". Upload it in Data Management › Imports.</p>")
    return {"subject": subject[:255], "html": "\n".join(body), "period_key": period}


# ------------------------------------------------------------
# Sending and the log
# ------------------------------------------------------------

def _logged(db: Session, tenant: dict, source_key: str, period_key: str) -> bool:
    return (
        db.query(DataEmailLog.id)
        .filter(DataEmailLog.company_id == tenant["company_id"], DataEmailLog.mine_id == tenant["mine_id"],
                DataEmailLog.source_key == source_key, DataEmailLog.period_key == period_key,
                DataEmailLog.status.in_(("sent", "skipped")))
        .first()
        is not None
    )


def deliver(db: Session, tenant: dict, row: DataSource, message: dict, to: list[str], now: datetime,
            sender: Optional[Callable] = None) -> DataEmailLog:
    """Send one message and log it. Never raises for a mail problem."""

    if not to:
        status_, error_ = "skipped", "owner has no email"
    else:
        try:
            (sender or send_graph_mail)(to, message["subject"], message["html"], ())
            status_, error_ = "sent", None
        except MailNotConfigured as exc:
            status_, error_ = "skipped", str(exc)
        except Exception as exc:  # logged; tried again on the next run
            logger.exception("Data late-report email failed")
            status_, error_ = "failed", str(exc)
    log = DataEmailLog(
        company_id=tenant["company_id"], mine_id=tenant["mine_id"], source_key=row.key,
        period_key=message["period_key"], recipients=len(to), status=status_,
        error=(error_ or None) and error_[:500], subject=message["subject"], sent_at=as_utc(now),
    )
    db.add(log)
    db.flush()
    return log


def due_emails(db: Session, tenant: dict, modules: dict, now: datetime) -> list[tuple[DataSource, dict]]:
    """(source, state) for every late source whose email is on and not yet handled for that report."""

    out = []
    for row in health_service.ensure_sources(db, tenant, modules):
        if row.alert_enabled is False or not row.owner_user_id:
            continue
        shown = health_service.serialize_source(db, tenant, row, now)
        if shown["status"] != "late" or not shown["late_period"]:
            continue
        if _logged(db, tenant, row.key, shown["late_period"]):
            continue
        due_at = datetime.fromisoformat(shown["due_at"]).astimezone(SITE_ZONE) if shown["due_at"] else None
        out.append((row, {"period": shown["late_period"], "due_at": due_at}))
    return out


def run_tenant(db: Session, tenant: dict, now: datetime, *, dry_run: bool = False,
               sender: Optional[Callable] = None, modules: Optional[dict] = None) -> list[dict]:
    """One mine's minute: send what is due. Commits (a dry run changes nothing)."""

    now = as_utc(now)
    if modules is None:
        modules = module_license_service.enabled_modules(db, int(tenant["company_id"]), int(tenant["mine_id"]))
    results = []
    for row, state in due_emails(db, tenant, modules, now):
        message = late_message(row, state)
        address = owner_email(db, tenant, row)
        to = [address] if address else []
        if dry_run:
            results.append({"source": row.key, "period": message["period_key"], "status": "dry_run",
                            "recipients": len(to), "subject": message["subject"]})
            continue
        log = deliver(db, tenant, row, message, to, now, sender=sender)
        db.commit()
        results.append({"source": row.key, "period": message["period_key"], "status": log.status,
                        "recipients": len(to), "error": log.error})
    if dry_run:
        db.rollback()
    return results


def data_tenants(db: Session) -> list[dict]:
    """Every mine that has Data Management sources."""

    rows = db.query(DataSource.company_id, DataSource.mine_id).distinct().all()
    return [{"company_id": int(c), "mine_id": int(m)} for c, m in rows]


def email_log(db: Session, tenant: dict, limit: int = 20) -> list[dict]:
    rows = (
        db.query(DataEmailLog)
        .filter(DataEmailLog.company_id == tenant["company_id"], DataEmailLog.mine_id == tenant["mine_id"])
        .order_by(DataEmailLog.sent_at.desc(), DataEmailLog.id.desc())
        .limit(limit)
        .all()
    )
    return [{"id": r.id, "source_key": r.source_key, "period_key": r.period_key, "recipients": r.recipients,
             "status": r.status, "error": r.error, "subject": r.subject, "sent_at": iso(r.sent_at)} for r in rows]
