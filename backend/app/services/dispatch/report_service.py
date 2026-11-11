"""
Shift report (board 07), checker shift close and handover notes.

The report is worked out from the records when read. Approval freezes
it in a snapshot; a later trip or delay change keeps its reason, marks
the report `changed_after_approval` and is listed beside the snapshot,
which is never rewritten (report_marks.py). Who may approve or return a
report is a Setup choice (decision D8), not code.
"""

from __future__ import annotations

import html
import io
from collections import Counter
from datetime import datetime, timedelta
from typing import Optional

from fastapi import status
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy.orm import Session

from app.auth.dependencies import ROLE_DISPATCHER, ROLE_LOAD_CHECKER, normalize_role
from app.models.company import CompanySettings
from app.models.dispatch import DispatchMaterial, DispatchPoint
from app.models.dispatch_records import DispatchPlanLoader, DispatchShift, DispatchSyncConflict, DispatchTrip
from app.models.dispatch_reports import DispatchHandoverNote, DispatchShiftClose, DispatchShiftReport
from app.models.equipment import Equipment
from app.models.mine import MineSettings
from app.schemas.dispatch import REPORT_APPROVER_CHOICES
from app.services.dispatch import delay_service, plan_service, shift_service
from app.services.dispatch.common import as_utc, error, iso, scope, user_name
from app.services.dispatch.defaults import MORNING_EMAIL_ROLES, ensure_settings
from app.services.dispatch.report_text import TEXT, lang_of


# ------------------------------------------------------------
# Who approves (Setup, decision D8)
# ------------------------------------------------------------

def approver_roles(settings) -> list[str]:
    return list(settings.report_approver_roles or REPORT_APPROVER_CHOICES)


def may_approve(settings, user) -> bool:
    return normalize_role(getattr(user, "role", None)) in approver_roles(settings)


def email_roles(settings) -> list[str]:
    return list(settings.morning_email_roles if settings.morning_email_roles is not None else MORNING_EMAIL_ROLES)


def site_names(db: Session, tenant: dict) -> tuple[str, str]:
    company = db.query(CompanySettings).filter(CompanySettings.id == tenant["company_id"]).first()
    mine = db.query(MineSettings).filter(MineSettings.id == tenant["mine_id"]).first()
    return (getattr(company, "company_name", None) or "", getattr(mine, "mine_name", None) or "")


def report_row(db: Session, tenant: dict, shift_id: int, create: bool = False) -> Optional[DispatchShiftReport]:
    row = db.query(DispatchShiftReport).filter_by(**scope(tenant), shift_id=shift_id).first()
    if row is None and create:
        row = DispatchShiftReport(**scope(tenant), shift_id=shift_id, status="draft", changes=[],
                                  changed_after_approval=False)
        db.add(row)
        db.flush()
    return row


# ------------------------------------------------------------
# Live figures
# ------------------------------------------------------------

def _tonnes(rows: list[DispatchTrip]) -> Optional[float]:
    """Nominal tonnes, or None when any trip has no load factor: never a partial sum."""

    if any(t.nominal_t is None for t in rows):
        return None
    return round(sum(float(t.nominal_t) for t in rows), 1)


def _known(rows: list[DispatchTrip]) -> float:
    return round(sum(float(t.nominal_t) for t in rows if t.nominal_t is not None), 1)


def _pct(done, planned) -> Optional[float]:
    if done is None or not planned:
        return None
    return round(float(done) / float(planned) * 100.0, 1)


def _most_common(values) -> Optional[int]:
    values = [v for v in values if v is not None]
    return Counter(values).most_common(1)[0][0] if values else None


def notes(db: Session, tenant: dict, shift_id: int) -> list[dict]:
    names = {e.id: e.code for e in db.query(Equipment).filter_by(**scope(tenant)).all()}
    rows = (
        db.query(DispatchHandoverNote)
        .filter_by(**scope(tenant), shift_id=shift_id)
        .order_by(DispatchHandoverNote.created_at, DispatchHandoverNote.id)
        .all()
    )
    return [
        {
            "id": r.id, "author_name": r.author_name, "author_role": r.author_role,
            "equipment_id": r.equipment_id, "equipment": names.get(r.equipment_id), "text": r.text,
            "created_at": iso(r.created_at),
        }
        for r in rows
    ]


def closes(db: Session, tenant: dict, shift_id: int, trips: Optional[list[DispatchTrip]] = None) -> list[dict]:
    """The latest close per loading unit, with the counts compared to the server now."""

    names = {e.id: e.code for e in db.query(Equipment).filter_by(**scope(tenant)).all()}
    if trips is None:
        trips = db.query(DispatchTrip).filter_by(**scope(tenant), shift_id=shift_id).filter(DispatchTrip.status != "void").all()
    latest: dict[int, DispatchShiftClose] = {}
    for row in (
        db.query(DispatchShiftClose)
        .filter_by(**scope(tenant), shift_id=shift_id)
        .order_by(DispatchShiftClose.submitted_at, DispatchShiftClose.id)
        .all()
    ):
        latest[row.loader_equipment_id] = row
    out = []
    for loader_id, row in latest.items():
        now_counts = Counter(t.truck_equipment_id for t in trips if t.loader_equipment_id == loader_id)
        phone = {int(k): int(v) for k, v in (row.counts or {}).items()}
        mismatch = [
            {"truck": names.get(truck), "phone": phone.get(truck, 0), "server": now_counts.get(truck, 0)}
            for truck in sorted(set(phone) | set(now_counts))
            if phone.get(truck, 0) != now_counts.get(truck, 0)
        ]
        out.append({
            "id": row.id, "loader_equipment_id": loader_id, "loader": names.get(loader_id),
            "checker_name": row.checker_name, "submitted_at": iso(row.submitted_at), "confirmed": row.confirmed,
            "phone_total": sum(phone.values()), "server_total": sum(now_counts.values()),
            "mismatch": mismatch,
        })
    return out


def build(db: Session, tenant: dict, shift: DispatchShift, now: datetime) -> dict:
    """Everything board 07 shows, worked out from the records now."""

    now = as_utc(now)
    end = min(now, as_utc(shift.ends_at))
    equipment = {e.id: e for e in db.query(Equipment).filter_by(**scope(tenant)).all()}
    materials = {m.id: m for m in db.query(DispatchMaterial).filter_by(**scope(tenant)).all()}
    points = {p.id: p for p in db.query(DispatchPoint).filter_by(**scope(tenant)).all()}
    trips = (
        db.query(DispatchTrip)
        .filter_by(**scope(tenant), shift_id=shift.id)
        .filter(DispatchTrip.status != "void")
        .order_by(DispatchTrip.loaded_at, DispatchTrip.id)
        .all()
    )
    plan = plan_service.published_plan(db, tenant, shift.id)
    lines = (
        db.query(DispatchPlanLoader).filter_by(**scope(tenant), plan_id=plan.id).order_by(DispatchPlanLoader.id).all()
        if plan is not None else []
    )
    check = plan_service.check_plan(db, tenant, plan) if plan is not None else None
    line_figures = {row["loader_equipment_id"]: row for row in (check or {}).get("lines", [])}
    plan_by_material = {row["material_id"]: row for row in (check or {}).get("by_material", [])}

    loader_ids = list(dict.fromkeys([line.loader_equipment_id for line in lines] + [t.loader_equipment_id for t in trips]))
    loaders = []
    for loader_id in loader_ids:
        line = next((x for x in lines if x.loader_equipment_id == loader_id), None)
        mine = [t for t in trips if t.loader_equipment_id == loader_id]
        cycles = [float(t.cycle_min) for t in mine if t.cycle_min is not None and not t.cycle_spans_delay]
        material_id = (line.material_id if line else None) or _most_common(t.material_id for t in mine)
        dump_id = (line.dump_point_id if line else None) or _most_common(t.dump_point_id for t in mine)
        planned = line.planned_trips if line else None
        material = materials.get(material_id)
        loaders.append({
            "loader_equipment_id": loader_id,
            "loader": equipment[loader_id].code if loader_id in equipment else None,
            "material": material.name if material else None,
            "material_kind": material.kind if material else None,
            "dump_point": (points[dump_id].name or points[dump_id].code) if dump_id in points else None,
            "trips": len(mine),
            "planned_trips": planned,
            "nominal_t": _tonnes(mine),
            "known_t": _known(mine),
            "planned_t": line_figures.get(loader_id, {}).get("nominal_t"),
            "done_pct": _pct(len(mine), planned),
            "avg_cycle_min": round(sum(cycles) / len(cycles), 1) if cycles else None,
        })

    material_ids = list(dict.fromkeys([line.material_id for line in lines if line.material_id] + [t.material_id for t in trips]))
    by_material = []
    for material_id in material_ids:
        mine = [t for t in trips if t.material_id == material_id]
        planned_trips = sum(line.planned_trips or 0 for line in lines if line.material_id == material_id) or None
        planned_t = plan_by_material.get(material_id, {}).get("nominal_t")
        done_t = _tonnes(mine)
        material = materials.get(material_id)
        by_material.append({
            "material_id": material_id,
            "name": material.name if material else None,
            "kind": material.kind if material else None,
            "trips": len(mine),
            "planned_trips": planned_trips,
            "nominal_t": done_t,
            "planned_t": planned_t,
            "trips_pct": _pct(len(mine), planned_trips),
            "tonnes_pct": _pct(done_t, planned_t),
        })

    total_t = _tonnes(trips)
    planned_total_t = (check or {}).get("total_nominal_t")
    totals = {
        "trips": len(trips),
        "planned_trips": (check or {}).get("total_trips"),
        "nominal_t": total_t,
        "known_t": _known(trips),
        "planned_t": planned_total_t,
        "trips_without_factor": sum(1 for t in trips if t.nominal_t is None),
        "tonnes_pct": _pct(total_t, planned_total_t),
        "trips_pct": _pct(len(trips), (check or {}).get("total_trips")),
    }

    model = delay_service.time_model(db, tenant, shift, now)
    delays = delay_service.list_delays(db, tenant, shift_id=shift.id, now=now)
    labels: dict[str, set] = {}
    for item in delays["items"] + delays["computed"]:
        if item.get("status") == "void":
            continue
        labels.setdefault(item["reason_code"], set()).add(item.get("equipment"))
    by_reason = []
    for row in delays["by_reason"]:
        units = sorted(x for x in labels.get(row["reason_code"], set()) if x)
        by_reason.append({**row, "equipment": units[0] if len(units) == 1 else None, "machines": len(units)})

    shift_closes = closes(db, tenant, shift.id, trips)
    latest_by_truck: dict[int, DispatchTrip] = {}
    for trip in trips:
        latest_by_truck[trip.truck_equipment_id] = trip
    trip_ids = [t.id for t in trips]
    conflicts = (
        db.query(DispatchSyncConflict)
        .filter_by(**scope(tenant), status="open", record_type="trip")
        .filter(DispatchSyncConflict.record_id.in_(trip_ids))
        .count()
        if trip_ids else 0
    )
    expected_checkers = sum(1 for line in lines if line.checker_user_id or line.checker_name)
    quality = {
        "closes_sent": len(shift_closes),
        "closes_expected": expected_checkers,
        "close_mismatches": sum(1 for c in shift_closes if c["mismatch"]),
        "radio": sum(1 for t in trips if t.source == "dispatcher_radio"),
        "excel": sum(1 for t in trips if t.source == "excel"),
        "phone": sum(1 for t in trips if t.source == "checker_phone"),
        "corrected": sum(1 for t in trips if t.status == "corrected"),
        "review": sum(1 for t in trips if t.status == "needs_review"),
        # A truck whose last trip has no dump and no later load.
        "open": sum(1 for t in latest_by_truck.values() if t.lifecycle == "open"),
        "conflicts": conflicts,
    }

    return {
        "generated_at": iso(now),
        "as_of": iso(end),
        "shift": shift_service.serialize(db, tenant, shift),
        "plan_version": plan.version if plan is not None else None,
        "totals": totals,
        "by_material": by_material,
        "loaders": loaders,
        "time_model": {
            key: model.get(key)
            for key in ("trucks", "total", "worked", "operating", "planned", "technical", "availability", "utilisation", "queue_estimated")
        },
        "delays": {
            "total_minutes": round(sum(r["minutes"] for r in by_reason), 1),
            "by_reason": by_reason,
        },
        "notes": notes(db, tenant, shift.id),
        "closes": shift_closes,
        "quality": quality,
    }


def view(db: Session, tenant: dict, shift: DispatchShift, now: datetime, user) -> dict:
    """The page's data: live figures, and the frozen snapshot once approved."""

    now = as_utc(now)
    settings = ensure_settings(db, tenant)
    row = report_row(db, tenant, shift.id)
    ended = now >= as_utc(shift.ends_at)
    state = row.status if row is not None else "draft"
    due_at = as_utc(shift.ends_at) + timedelta(minutes=settings.report_approval_minutes)
    live = build(db, tenant, shift, now)
    return {
        "shift": live["shift"],
        "status": state if ended else "in_progress",
        "ended": ended,
        "live": live,
        "snapshot": row.snapshot if row is not None and row.status == "approved" else None,
        "approved_by_name": row.approved_by_name if row else None,
        "approved_at": iso(row.approved_at) if row else None,
        "returned_reason": row.returned_reason if row else None,
        "returned_by_name": row.returned_by_name if row else None,
        "returned_at": iso(row.returned_at) if row else None,
        "changed_after_approval": bool(row.changed_after_approval) if row else False,
        "changes": (row.changes or []) if row else [],
        "approval_due_at": iso(due_at),
        "overdue": ended and state != "approved" and now > due_at,
        "approver_roles": approver_roles(settings),
        "can_approve": may_approve(settings, user),
        "email": {
            "enabled": settings.morning_email_enabled,
            "time": settings.morning_email_time,
            "roles": email_roles(settings),
        },
        "emailed_at": iso(row.emailed_at) if row else None,
    }


# ------------------------------------------------------------
# Approve and return
# ------------------------------------------------------------

def approve(db: Session, tenant: dict, shift: DispatchShift, user, now: datetime, confirmed: bool) -> DispatchShiftReport:
    settings = ensure_settings(db, tenant)
    if not may_approve(settings, user):
        raise error("not_report_approver", "Your role does not approve shift reports (Setup)", status.HTTP_403_FORBIDDEN)
    if as_utc(now) < as_utc(shift.ends_at):
        raise error("shift_not_ended", "The shift has not ended yet", status.HTTP_409_CONFLICT)
    if not confirmed:
        raise error("confirm_required", "Confirm that the counts and notes were checked")
    row = report_row(db, tenant, shift.id, create=True)
    if row.status == "approved":
        raise error("report_approved", "This report is already approved", status.HTTP_409_CONFLICT)
    review = (
        db.query(DispatchTrip.id)
        .filter_by(**scope(tenant), shift_id=shift.id, status="needs_review")
        .count()
    )
    if review:
        raise error("review_pending", f"{review} trips still need review in the trip log", status.HTTP_409_CONFLICT)

    row.snapshot = build(db, tenant, shift, now)
    row.status = "approved"
    row.approved_by_user_id = getattr(user, "id", None)
    row.approved_by_name = user_name(user)
    row.approved_at = as_utc(now)
    row.changed_after_approval = False
    row.changes = []
    shift.status = "approved"
    db.flush()
    return row


def return_report(db: Session, tenant: dict, shift: DispatchShift, user, now: datetime, reason: str) -> DispatchShiftReport:
    settings = ensure_settings(db, tenant)
    if not may_approve(settings, user):
        raise error("not_report_approver", "Your role does not approve shift reports (Setup)", status.HTTP_403_FORBIDDEN)
    if as_utc(now) < as_utc(shift.ends_at):
        raise error("shift_not_ended", "The shift has not ended yet", status.HTTP_409_CONFLICT)
    row = report_row(db, tenant, shift.id, create=True)
    row.status = "returned"
    row.returned_reason = reason
    row.returned_by_name = user_name(user)
    row.returned_at = as_utc(now)
    if shift.status == "approved":
        shift.status = "closed"
    db.flush()
    return row


# ------------------------------------------------------------
# Handover notes and the checker's shift close
# ------------------------------------------------------------

def _author_role(user) -> str:
    role = normalize_role(getattr(user, "role", None))
    if role == ROLE_LOAD_CHECKER:
        return "checker"
    if role == ROLE_DISPATCHER:
        return "dispatcher"
    return "supervisor"


def add_note(
    db: Session,
    tenant: dict,
    shift: DispatchShift,
    user,
    text: str,
    equipment_id: Optional[int] = None,
    client_uuid: Optional[str] = None,
) -> DispatchHandoverNote:
    if equipment_id is not None and db.query(Equipment.id).filter_by(**scope(tenant), id=equipment_id).first() is None:
        raise error("equipment_not_found", "Equipment not found")
    row = DispatchHandoverNote(
        **scope(tenant), shift_id=shift.id, author_user_id=getattr(user, "id", None), author_name=user_name(user),
        author_role=_author_role(user), equipment_id=equipment_id, text=text.strip(), client_uuid=client_uuid,
    )
    db.add(row)
    db.flush()
    return row


def add_close(
    db: Session,
    tenant: dict,
    *,
    loader_id: int,
    counts: dict,
    confirmed: bool,
    user,
    when: datetime,
    device_id: Optional[str],
    client_uuid: Optional[str],
    note: Optional[str] = None,
) -> tuple[DispatchShiftClose, list[dict]]:
    """The checker's end-of-shift summary (sync op shift.close)."""

    if db.query(Equipment.id).filter_by(**scope(tenant), id=loader_id).first() is None:
        raise error("equipment_not_found", "Loading unit not found at this site")
    try:
        phone = {int(k): int(v) for k, v in (counts or {}).items()}
    except (TypeError, ValueError):
        raise error("op_malformed", "counts must map truck ids to numbers")
    shift = shift_service.shift_at(db, tenant, when)
    trips = (
        db.query(DispatchTrip)
        .filter_by(**scope(tenant), shift_id=shift.id, loader_equipment_id=loader_id)
        .filter(DispatchTrip.status != "void")
        .all()
    )
    server = Counter(t.truck_equipment_id for t in trips)
    row = DispatchShiftClose(
        **scope(tenant), shift_id=shift.id, loader_equipment_id=loader_id, checker_user_id=getattr(user, "id", None),
        checker_name=user_name(user), submitted_at=as_utc(when), counts={str(k): v for k, v in phone.items()},
        server_counts={str(k): v for k, v in server.items()}, confirmed=bool(confirmed), device_id=device_id,
        client_uuid=client_uuid,
    )
    db.add(row)
    if note and note.strip():
        add_note(db, tenant, shift, user, note, loader_id)
    db.flush()
    mismatch = [
        {"truck_equipment_id": truck, "phone": phone.get(truck, 0), "server": server.get(truck, 0)}
        for truck in sorted(set(phone) | set(server))
        if phone.get(truck, 0) != server.get(truck, 0)
    ]
    return row, mismatch


# ------------------------------------------------------------
# Files: PDF and Excel
# ------------------------------------------------------------

def _num(value, digits: int = 0) -> str:
    if value is None:
        return "—"
    return f"{value:,.{digits}f}"


def _pct_text(value) -> str:
    return "—" if value is None else f"{value:.1f}%"


def _local(value, zone) -> Optional[datetime]:
    return as_utc(datetime.fromisoformat(value) if isinstance(value, str) else value).astimezone(zone) if value else None


def shift_title(shift: dict, zone, lang: str) -> str:
    start = _local(shift["starts_at"], zone)
    end = _local(shift["ends_at"], zone)
    name = shift.get("pattern_name_en") if lang == "en" and shift.get("pattern_name_en") else shift.get("pattern_name")
    crew = f" · {shift['crew_name']}" if shift.get("crew_name") else ""
    return f"{name or shift.get('pattern_code')} · {start:%m.%d %H:%M} – {end:%m.%d %H:%M}{crew}"


def file_data(db: Session, tenant: dict, shift: DispatchShift, now: datetime) -> tuple[dict, dict]:
    """(report view, figures to print): the approved snapshot when there is one."""

    data = view(db, tenant, shift, now, None)
    figures = data["snapshot"] or data["live"]
    return data, figures


def pdf_bytes(db: Session, tenant: dict, shift: DispatchShift, now: datetime) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from app.services.report_localization import ensure_report_pdf_fonts

    settings = ensure_settings(db, tenant)
    lang = lang_of(settings.report_language)
    t = TEXT[lang]
    zone = shift_service.zone_for(db, tenant)
    data, f = file_data(db, tenant, shift, now)
    company, mine = site_names(db, tenant)
    fonts = ensure_report_pdf_fonts("mn")  # DejaVu covers Cyrillic in both languages
    regular, bold = fonts["regular"], fonts["bold"]
    navy, muted, line = colors.HexColor("#10234f"), colors.HexColor("#475569"), colors.HexColor("#e2e8f0")

    def style(name, size, font=regular, color=colors.HexColor("#0f172a"), **kw):
        return ParagraphStyle(name, fontName=font, fontSize=size, leading=size * 1.3, textColor=color, **kw)

    s_kicker, s_title, s_sub = style("k", 8, bold, muted), style("t", 18, bold, navy), style("s", 9, regular, muted)
    s_label, s_value, s_small = style("l", 8, bold, muted), style("v", 15, bold, navy), style("sm", 8, regular, muted)
    s_h2, s_body, s_cell, s_head = style("h2", 11, bold, navy, spaceBefore=6), style("b", 9), style("c", 8.5), style("ch", 8, bold, muted)
    esc = html.escape
    totals, model = f["totals"], f["time_model"]

    status_line = (
        t["approved"].format(time=_local(data["approved_at"], zone).strftime("%m.%d %H:%M"), name=data["approved_by_name"] or "")
        if data["status"] == "approved" else
        t["returned"].format(name=data["returned_by_name"] or "", reason=data["returned_reason"] or "")
        if data["status"] == "returned" else t["not_approved"]
    )

    def tile(label, value, sub):
        return [Paragraph(esc(label), s_label), Paragraph(esc(value), s_value), Paragraph(esc(sub), s_small)]

    tiles = [tile(t["total"], f"{_num(totals['nominal_t'])} {t['t']}",
                  f"{t['plan']} {_num(totals['planned_t'])} · {_pct_text(totals['tonnes_pct'])}")]
    for m in f["by_material"][:2]:
        tiles.append(tile(m["name"] or "", f"{_num(m['nominal_t'])} {t['t']}",
                          f"{m['trips']} / {m['planned_trips'] or '—'} {t['trips']} · {_pct_text(m['trips_pct'])}"))
    tiles.append(tile(t["trucks"], _pct_text(model["availability"] * 100 if model["availability"] is not None else None),
                      f"{t['availability']} · {t['utilisation']} {_pct_text(model['utilisation'] * 100 if model['utilisation'] is not None else None)}"))
    width = 180 * mm / len(tiles)
    grid = Table([tiles], colWidths=[width] * len(tiles))
    grid.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOX", (0, 0), (-1, -1), 0.5, line),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, line), ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))

    def table(head, rows, widths):
        body = [[Paragraph(esc(h), s_head) for h in head]] + [[Paragraph(esc(str(c)), s_cell) for c in r] for r in rows]
        out = Table(body, colWidths=[w * mm for w in widths])
        out.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, line), ("TOPPADDING", (0, 0), (-1, -1), 3),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        return out

    loader_rows = [
        [r["loader"] or "", f"{r['material'] or '—'} → {r['dump_point'] or '—'}", f"{r['trips']} / {r['planned_trips'] or '—'}",
         _num(r["nominal_t"]), _pct_text(r["done_pct"]), f"{_num(r['avg_cycle_min'], 1)} {t['min']}" if r["avg_cycle_min"] else "—"]
        for r in f["loaders"]
    ]
    delay_rows = [
        [r["reason"] or r["reason_code"], t["categories"].get(r["category"], r["category"]),
         r["equipment"] or (t["machines"].format(n=r["machines"]) if r["machines"] else "—"), _num(r["minutes"])]
        for r in f["delays"]["by_reason"][:8]
    ]
    q = f["quality"]
    story = [
        Paragraph(esc(f"{t['dispatch']} · {t['report']}"), s_kicker),
        Paragraph(esc(shift_title(f["shift"], zone, lang)), s_title),
        Paragraph(esc(f"{company} · {mine} · {status_line}"), s_sub),
        Spacer(1, 5 * mm), grid, Spacer(1, 2 * mm), Paragraph(esc(t["nominal_note"]), s_small),
    ]
    if totals["trips_without_factor"]:
        story.append(Paragraph(esc(t["missing_factor"].format(n=totals["trips_without_factor"])), s_small))
    if data["changed_after_approval"]:
        story.append(Paragraph(esc(t["changed"].format(
            n=len(data["changes"]), approved=_num(f["totals"]["nominal_t"]), now=_num(data["live"]["totals"]["nominal_t"]))), s_body))
    story += [
        Paragraph(esc(t["by_loader"]), s_h2), table(t["cols_loader"], loader_rows, [24, 62, 24, 24, 20, 26]),
        Paragraph(esc(f"{t['main_delays']} · {_num(f['delays']['total_minutes'])} {t['equipment_minutes']}"), s_h2),
        table(t["cols_delay"], delay_rows, [70, 40, 40, 30]),
        Paragraph(esc(t["handover"]), s_h2),
    ]
    for note in f["notes"] or []:
        who = f"{t['roles'].get(note['author_role'], note['author_role'])} {note['author_name'] or ''}".strip()
        story.append(Paragraph(esc(f"• {note['text']} · {who}"), s_body))
    if not f["notes"]:
        story.append(Paragraph(esc(t["no_notes"]), s_small))
    story += [
        Paragraph(esc(t["quality"]), s_h2),
        Paragraph(esc(f"{t['closes']}: {q['closes_sent']} / {q['closes_expected']} · {t['radio']}: {q['radio']} · "
                      f"{t['corrected']}: {q['corrected']} · {t['open']}: {q['open']} · {t['review']}: {q['review']}"), s_body),
        Spacer(1, 6 * mm),
        Paragraph(esc(t["generated"].format(time=as_utc(now).astimezone(zone).strftime("%Y-%m-%d %H:%M"))), s_small),
    ]
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                            bottomMargin=14 * mm, title=f"{t['report']} · {shift_title(f['shift'], zone, lang)}")
    doc.build(story)
    return buffer.getvalue()


def xlsx_bytes(db: Session, tenant: dict, shift: DispatchShift, now: datetime) -> bytes:
    settings = ensure_settings(db, tenant)
    lang = lang_of(settings.report_language)
    t = TEXT[lang]
    zone = shift_service.zone_for(db, tenant)
    data, f = file_data(db, tenant, shift, now)
    book = Workbook()

    def sheet(title, header, rows, first=False):
        ws = book.active if first else book.create_sheet()
        ws.title = title[:31]
        ws.append(header)
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for row in rows:
            ws.append(row)
        for column in ws.columns:
            ws.column_dimensions[column[0].column_letter].width = 20

    totals, model = f["totals"], f["time_model"]
    summary_values = [
        shift_title(f["shift"], zone, lang), t["status"].get(data["status"], data["status"]), totals["nominal_t"],
        totals["planned_t"], totals["tonnes_pct"], totals["trips"], totals["planned_trips"],
        round(model["availability"] * 100, 1) if model["availability"] is not None else None,
        round(model["utilisation"] * 100, 1) if model["utilisation"] is not None else None,
    ]
    sheet(t["sheet_summary"], ["", ""], list(zip(t["summary_rows"], summary_values)), first=True)
    sheet(t["sheet_loaders"], t["cols_loader"] + [t["plan"]], [
        [r["loader"], f"{r['material'] or ''} → {r['dump_point'] or ''}", r["trips"], r["nominal_t"], r["done_pct"],
         r["avg_cycle_min"], r["planned_trips"]]
        for r in f["loaders"]
    ])
    sheet(t["sheet_delays"], t["cols_delay"], [
        [r["reason"] or r["reason_code"], t["categories"].get(r["category"], r["category"]), r["equipment"] or r["machines"], r["minutes"]]
        for r in f["delays"]["by_reason"]
    ])
    sheet(t["sheet_notes"], t["cols_notes"], [
        [_local(n["created_at"], zone).strftime("%H:%M") if n["created_at"] else "", n["author_name"],
         t["roles"].get(n["author_role"], n["author_role"]), n["equipment"] or "", n["text"]]
        for n in f["notes"]
    ])
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def file_name(db: Session, tenant: dict, shift: DispatchShift, ext: str) -> str:
    return f"dispatch_shift_report_{shift.shift_date.isoformat()}_{shift.id}.{ext}"
