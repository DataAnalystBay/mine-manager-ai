"""
Dispatch emails: the morning shift email, a shift report sent by hand,
and alert emails. Sent through the shared Microsoft Graph sender
(app/services/graph_mail_service.py, from Fuel Phase 4), which is used
as it is: Dispatch adds only its own recipients, texts and send log.

Every attempt is written to dispatch_email_log. An automatic send that
is already logged as sent is never repeated, so the scheduler can run
as often as it likes. Without the MS_GRAPH_* settings nothing is sent
and the attempt is logged as skipped. A dry run builds the message and
the recipient list and sends nothing.
"""

from __future__ import annotations

import html
import logging
import os
from datetime import datetime, timedelta
from typing import Callable, Optional

from sqlalchemy.orm import Session

from app.auth.dependencies import normalize_role
from app.models.auth_company import Company
from app.models.company import CompanySettings
from app.models.dispatch import DispatchAlertRule
from app.models.dispatch_records import DispatchShift
from app.models.dispatch_reports import DispatchAlert, DispatchEmailLog
from app.models.mine import MineSettings
from app.models.module_license import MineModule
from app.models.user import User
from app.services.dispatch import alert_service, report_service, rules, shift_service
from app.services.dispatch.common import as_utc, iso, scope, user_name
from app.services.dispatch.defaults import ensure_settings
from app.services.dispatch.report_text import TEXT, lang_of
from app.services.graph_mail_service import MailNotConfigured, send_graph_mail


logger = logging.getLogger(__name__)

PDF_MIME = "application/pdf"


# ------------------------------------------------------------
# Recipients: active users of the mine's company, by role
# ------------------------------------------------------------

def recipients(db: Session, tenant: dict, roles: list[str]) -> list[str]:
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
    wanted = {normalize_role(r) for r in roles}
    out = {
        user.email
        for user in db.query(User).filter(User.company_id.in_(auth_ids)).all()
        if user.is_active and user.email and normalize_role(user.role) in wanted
    }
    return sorted(out)


def alert_recipients(db: Session, tenant: dict, rule: Optional[DispatchAlertRule]) -> list[str]:
    """The rule's roles plus its extra addresses (people without an app role, D5-2)."""

    if rule is None:
        return []
    people = set(recipients(db, tenant, list(rule.recipient_roles or [])))
    people |= {address.lower() for address in (rule.recipient_emails or []) if address}
    return sorted(people)


# ------------------------------------------------------------
# Messages
# ------------------------------------------------------------

def _num(value, digits: int = 0) -> str:
    return "—" if value is None else f"{value:,.{digits}f}"


def _pct(value) -> str:
    return "—" if value is None else f"{value:.1f}%"


def _report_link(shift_id: int) -> Optional[str]:
    base = os.getenv("APP_BASE_URL", "").strip().rstrip("/")
    return f"{base}/app/dispatch/report?shift={shift_id}" if base else None


def shift_block(db: Session, tenant: dict, shift: DispatchShift, now: datetime, lang: str) -> dict:
    """One shift's lines in the morning email (approved snapshot when there is one)."""

    t = TEXT[lang]
    zone = shift_service.zone_for(db, tenant)
    data, f = report_service.file_data(db, tenant, shift, now)
    totals = f["totals"]
    materials = ", ".join(
        t["ore_waste"].format(material=m["name"] or "", tonnes=_num(m["nominal_t"]), pct=_pct(m["trips_pct"]))
        for m in f["by_material"]
    )
    availability = f["time_model"]["availability"]
    losses = ", ".join(
        f"{r['reason'] or r['reason_code']}{' · ' + r['equipment'] if r['equipment'] else ''} {_num(r['minutes'])} {t['min']}"
        for r in f["delays"]["by_reason"] if r["category"] != "planned"
    )[:300]
    notes = [n["text"] for n in f["notes"]][:3]
    status_text = (
        t["approved"].format(time=as_utc(datetime.fromisoformat(data["approved_at"])).astimezone(zone).strftime("%H:%M"),
                             name=data["approved_by_name"] or "")
        if data["status"] == "approved" else t["not_approved"]
    )
    if data["changed_after_approval"]:
        status_text += ". " + t["changed"].format(
            n=len(data["changes"]), approved=_num(totals["nominal_t"]), now=_num(data["live"]["totals"]["nominal_t"])
        )
    return {
        "shift_id": shift.id,
        "title": report_service.shift_title(f["shift"], zone, lang),
        "headline": f"{_num(totals['nominal_t'])} {t['t']} ({_pct(totals['tonnes_pct'])})",
        "materials": materials,
        "availability": f"{t['availability']} {_pct(availability * 100 if availability is not None else None)}",
        "losses": losses,
        "notes": notes,
        "status": status_text,
        "approved": data["status"] == "approved",
        "link": _report_link(shift.id),
    }


def _shift_html(block: dict, t: dict) -> str:
    esc = html.escape
    parts = [
        f"<h3 style='margin:16px 0 4px;color:#10234f'>{esc(block['title'])} · {esc(block['headline'])}</h3>",
        f"<p style='margin:0;color:#475569'>{esc(block['status'])}</p>",
        f"<p style='margin:6px 0'>{esc(block['materials'])}. {esc(block['availability'])}.</p>",
    ]
    if block["losses"]:
        parts.append(f"<p style='margin:6px 0'><strong>{esc(t['main_loss'])}:</strong> {esc(block['losses'])}.</p>")
    for note in block["notes"]:
        parts.append(f"<p style='margin:6px 0'><strong>{esc(t['attention'])}:</strong> {esc(note)}</p>")
    if block["link"]:
        parts.append(f"<p style='margin:6px 0'><a href='{esc(block['link'])}'>{esc(t['open_report'])}</a></p>")
    return "".join(parts)


def morning_window(db: Session, tenant: dict, now: datetime) -> tuple[datetime, datetime, str]:
    """(from, to, local date) of today's morning email: the 24 hours before its send time."""

    settings = ensure_settings(db, tenant)
    zone = shift_service.zone_for(db, tenant)
    local = as_utc(now).astimezone(zone)
    hour, minute = (int(x) for x in (settings.morning_email_time or "08:15").split(":"))
    send_at = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    end = as_utc(send_at)
    return end - timedelta(hours=24), end, local.date().isoformat()


def morning_message(db: Session, tenant: dict, now: datetime) -> dict:
    settings = ensure_settings(db, tenant)
    lang = lang_of(settings.report_language)
    t = TEXT[lang]
    start, end, day = morning_window(db, tenant, now)
    # Every shift the patterns say ended in the window, even one with
    # nothing recorded (it shows as 0 trips rather than going missing).
    zone = shift_service.zone_for(db, tenant)
    first_day = as_utc(start).astimezone(zone).date()
    shifts: dict[int, DispatchShift] = {}
    for offset in range(-1, 2):
        shift_day = first_day + timedelta(days=offset)
        for pattern in shift_service._active_patterns(db, tenant):
            _starts, ends = rules.shift_window(shift_day, pattern.start_time, pattern.end_time, zone)
            if start < ends <= end:
                row = shift_service.ensure_shift(db, tenant, pattern.id, shift_day)
                shifts[row.id] = row
    for row in (
        db.query(DispatchShift)
        .filter_by(**scope(tenant))
        .filter(DispatchShift.ends_at > start, DispatchShift.ends_at <= end)
        .all()
    ):
        shifts.setdefault(row.id, row)
    shifts = sorted(shifts.values(), key=lambda s: as_utc(s.starts_at))
    blocks = [shift_block(db, tenant, s, now, lang) for s in shifts]
    _company, mine = report_service.site_names(db, tenant)
    body = "".join(_shift_html(b, t) for b in blocks) or f"<p>{html.escape(t['morning_none'])}</p>"
    html_text = (
        "<div style='font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#0f172a'>"
        f"<p style='color:#475569'>{html.escape(t['morning_intro'])}</p>{body}</div>"
    )
    return {
        "kind": "morning",
        "period_key": day,
        "subject": t["morning_subject"].format(mine=mine or t["dispatch"], date=day),
        "html": html_text,
        "shifts": blocks,
        "lang": lang,
    }


def report_message(db: Session, tenant: dict, shift: DispatchShift, now: datetime) -> dict:
    settings = ensure_settings(db, tenant)
    lang = lang_of(settings.report_language)
    t = TEXT[lang]
    block = shift_block(db, tenant, shift, now, lang)
    _company, mine = report_service.site_names(db, tenant)
    return {
        "kind": "report",
        "period_key": str(shift.id),
        "subject": t["report_subject"].format(mine=mine or t["dispatch"], shift=block["title"]),
        "html": "<div style='font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#0f172a'>"
                + _shift_html(block, t) + "</div>",
        "shifts": [block],
        "lang": lang,
    }


def alert_message(db: Session, tenant: dict, alert: DispatchAlert) -> dict:
    settings = ensure_settings(db, tenant)
    t = TEXT[lang_of(settings.report_language)]
    zone = shift_service.zone_for(db, tenant)
    rule = t["rules"].get(alert.rule_key, alert.rule_key)
    subject = alert.subject_label or ""
    since = as_utc(alert.raised_at).astimezone(zone).strftime("%H:%M")
    return {
        "kind": "alert",
        "period_key": str(alert.id),
        "subject": t["alert_subject"].format(rule=rule, subject=subject),
        "html": f"<p>{html.escape(t['alert_body'].format(rule=rule, subject=subject, time=since))}</p>",
    }


# ------------------------------------------------------------
# Sending and the log
# ------------------------------------------------------------

def _logged(db: Session, tenant: dict, kind: str, period_key: str) -> bool:
    """
    Already handled today. A skipped send (mail not configured, nobody to
    send to) counts too, so a run every minute logs it once a day; a
    failed send is tried again on the next run.
    """

    return (
        db.query(DispatchEmailLog.id)
        .filter_by(**scope(tenant), kind=kind, period_key=period_key, automatic=True)
        .filter(DispatchEmailLog.status.in_(("sent", "skipped")))
        .first()
        is not None
    )


def deliver(
    db: Session,
    tenant: dict,
    message: dict,
    to: list[str],
    now: datetime,
    *,
    attachments=(),
    user=None,
    sender: Optional[Callable] = None,
) -> DispatchEmailLog:
    """Send one message and log it. Never raises for a mail problem."""

    if not to:
        status_, error_ = "skipped", "no recipients"
    else:
        try:
            # Looked up when sending, so a test or dry run can replace it.
            (sender or send_graph_mail)(to, message["subject"], message["html"], attachments)
            status_, error_ = "sent", None
        except MailNotConfigured as exc:
            status_, error_ = "skipped", str(exc)
        except Exception as exc:  # logged; an automatic send is tried again on the next run
            logger.exception("Dispatch %s email failed", message["kind"])
            status_, error_ = "failed", str(exc)
    row = DispatchEmailLog(
        **scope(tenant), kind=message["kind"], period_key=message["period_key"], automatic=user is None,
        recipients=len(to), status=status_, error=(error_ or None) and error_[:500], subject=message["subject"][:255],
        sent_by_name=user_name(user) if user is not None else None, sent_at=as_utc(now),
    )
    db.add(row)
    db.flush()
    return row


def morning_due(db: Session, tenant: dict, now: datetime) -> Optional[str]:
    """Today's local date if the morning email should go out now, else None."""

    settings = ensure_settings(db, tenant)
    if not settings.morning_email_enabled:
        return None
    _start, send_at, day = morning_window(db, tenant, now)
    if as_utc(now) < send_at or _logged(db, tenant, "morning", day):
        return None
    return day


def send_report(
    db: Session,
    tenant: dict,
    shift: DispatchShift,
    now: datetime,
    user,
    *,
    dry_run: bool = False,
    sender: Optional[Callable] = None,
) -> dict:
    """The shift report (with its PDF) to the morning email's recipients, sent by hand."""

    settings = ensure_settings(db, tenant)
    message = report_message(db, tenant, shift, now)
    to = recipients(db, tenant, report_service.email_roles(settings))
    out = {"subject": message["subject"], "html": message["html"], "recipients": len(to), "dry_run": dry_run}
    if dry_run:
        return {**out, "status": "dry_run"}
    pdf = report_service.pdf_bytes(db, tenant, shift, now)
    row = deliver(db, tenant, message, to, now, user=user, sender=sender,
                  attachments=[(report_service.file_name(db, tenant, shift, "pdf"), pdf, PDF_MIME)])
    if row.status == "sent":
        report = report_service.report_row(db, tenant, shift.id, create=True)
        report.emailed_at = as_utc(now)
    return {**out, "status": row.status, "error": row.error}


def run_tenant(db: Session, tenant: dict, now: datetime, *, dry_run: bool = False,
               sender: Optional[Callable] = None) -> list[dict]:
    """One mine's minute: evaluate alerts, then send what is due. Commits."""

    now = as_utc(now)
    results: list[dict] = []
    counts = alert_service.evaluate(db, tenant, now)
    if dry_run:
        db.rollback()  # a dry run changes nothing
    else:
        db.commit()
    results.append({"kind": "alerts", "key": "evaluate", "status": "dry_run" if dry_run else "done", **counts})

    settings = ensure_settings(db, tenant)
    day = morning_due(db, tenant, now)
    if day is not None:
        to = recipients(db, tenant, report_service.email_roles(settings))
        if dry_run:
            message = morning_message(db, tenant, now)
            results.append({"kind": "morning", "key": day, "status": "dry_run", "recipients": len(to),
                            "subject": message["subject"]})
        else:
            message = morning_message(db, tenant, now)
            row = deliver(db, tenant, message, to, now, sender=sender)
            db.commit()
            results.append({"kind": "morning", "key": day, "status": row.status, "recipients": len(to), "error": row.error})

    rule_rows = {r.rule_key: r for r in db.query(DispatchAlertRule).filter_by(**scope(tenant)).all()}
    for alert in alert_service.pending_notices(db, tenant):
        rule = rule_rows.get(alert.rule_key)
        to = alert_recipients(db, tenant, rule)
        if dry_run:
            results.append({"kind": "alert", "key": str(alert.id), "status": "dry_run", "recipients": len(to)})
            continue
        row = deliver(db, tenant, alert_message(db, tenant, alert), to, now, sender=sender)
        alert.notify_status = row.status
        if row.status == "sent":
            alert.last_notified_at = now
        db.commit()
        results.append({"kind": "alert", "key": str(alert.id), "status": row.status, "recipients": len(to),
                        "error": row.error})
    return results


def dispatch_tenants(db: Session) -> list[dict]:
    rows = db.query(MineModule).filter(MineModule.module_key == "dispatch", MineModule.status == "active").all()
    return [{"company_id": r.company_id, "mine_id": r.mine_id} for r in rows]


def email_log(db: Session, tenant: dict, limit: int = 20) -> list[dict]:
    rows = (
        db.query(DispatchEmailLog)
        .filter_by(**scope(tenant))
        .order_by(DispatchEmailLog.sent_at.desc(), DispatchEmailLog.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id, "kind": r.kind, "period_key": r.period_key, "automatic": r.automatic,
            "recipients": r.recipients, "status": r.status, "error": r.error, "subject": r.subject,
            "sent_by_name": r.sent_by_name, "sent_at": iso(r.sent_at),
        }
        for r in rows
    ]
