"""
Data health for a site: where data comes from, whether it is arriving,
how complete each month is, what changed, and the shared reference data.

Missing is never zero: a day with no report counts as missing, and a
source that never sent anything says so.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.data_management import DataBatch, DataIssue, DataRecordVersion, DataSource
from app.models.equipment import Equipment
from app.models.shift_pattern import ShiftPattern
from app.services.data import datasets as ds_mod
from app.services.data.common import SITE_ZONE, as_utc, day_start_utc, error, iso, month_bounds, site_today, user_name, utc_now

# key -> (module, kind, expected)
SOURCES: dict[str, tuple[str, str, str]] = {
    "core.production": ("core", "file", "daily"),
    "core.fleet": ("core", "file", "daily"),
    "core.plant": ("core", "file", "daily"),
    "core.safety": ("core", "file", "daily"),
    "fuel.fills": ("fuel", "app", "daily"),
    "fuel.dips": ("fuel", "app", "daily"),
    "fuel.imports": ("fuel", "file", "none"),
    "fuel.feed": ("fuel", "feed", "none"),
    "fuel.wialon": ("fuel", "connector", "none"),
    "dispatch.trips": ("dispatch", "app", "daily"),
    "dispatch.delays": ("dispatch", "app", "none"),
    "dispatch.imports": ("dispatch", "file", "none"),
}
EXPECTED = ("daily", "monthly", "none")


def _detect_expected(db: Session, tenant: dict, key: str, default: str) -> str:
    """A Core report already sent once a month (always dated the 1st) is monthly."""

    ds = ds_mod.get_dataset(key)
    if ds is None:
        return default
    first = ds_mod.first_day(db, tenant, ds)
    if first is None:
        return default
    days = ds_mod.present_days(db, tenant, ds, first, date.max)
    return "monthly" if len(days) >= 2 and all(d.day == 1 for d in days) else default


def _scope(tenant: dict) -> dict:
    return {"company_id": int(tenant["company_id"]), "mine_id": int(tenant["mine_id"])}


def _on(modules: dict, module: str) -> bool:
    return bool(modules.get(module, module == "core"))


# ------------------------------------------------------------
# Sources
# ------------------------------------------------------------

def ensure_sources(db: Session, tenant: dict, modules: dict) -> list[DataSource]:
    """
    The site's sources, created on first use. The first visit opens several
    requests at once and each may try to create them: the ones that lose
    the race use the rows the winner made instead of failing.
    """

    def stored() -> dict[str, DataSource]:
        return {r.key: r for r in db.query(DataSource).filter_by(**_scope(tenant)).all()}

    rows = stored()
    missing = [key for key, (module, _k, _e) in SOURCES.items() if _on(modules, module) and key not in rows]
    if missing:
        for key in missing:
            module, _kind, expected = SOURCES[key]
            if module == "core":
                expected = _detect_expected(db, tenant, key, expected)
            db.add(DataSource(**_scope(tenant), key=key, expected=expected))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        rows = stored()
    return [rows[k] for k in SOURCES if k in rows and _on(modules, SOURCES[k][0])]


def _latest(db: Session, model, column, tenant: dict, *conditions):
    query = db.query(func.max(column)).filter(model.company_id == tenant["company_id"], model.mine_id == tenant["mine_id"])
    for condition in conditions:
        query = query.filter(condition)
    return query.scalar()


def _arrival(db: Session, tenant: dict, key: str) -> dict:
    """{last_at, last_day, detail} for one source; safe if a module's tables are missing."""

    module = SOURCES[key][0]
    try:
        if module == "core":
            ds = ds_mod.get_dataset(key)
            last_day, written = ds_mod.last_seen(db, tenant, ds)
            return {"last_day": last_day, "last_at": written}
        if module == "fuel":
            from app.models.fuel import FuelConnector, FuelFeedEvent, FuelImportBatch, FuelTankDip, FuelTransaction

            if key == "fuel.fills":
                at = _latest(db, FuelTransaction, FuelTransaction.occurred_at, tenant,
                             FuelTransaction.txn_type == "fill", FuelTransaction.status != "void")
                return {"last_at": at}
            if key == "fuel.dips":
                return {"last_at": _latest(db, FuelTankDip, FuelTankDip.measured_at, tenant, FuelTankDip.is_void.is_(False))}
            if key == "fuel.imports":
                return {"last_at": _latest(db, FuelImportBatch, FuelImportBatch.imported_at, tenant)}
            if key == "fuel.feed":
                at = _latest(db, FuelFeedEvent, FuelFeedEvent.received_at, tenant)
                week = utc_now() - timedelta(days=7)
                rejected = db.query(func.count(FuelFeedEvent.id)).filter(
                    FuelFeedEvent.company_id == tenant["company_id"], FuelFeedEvent.mine_id == tenant["mine_id"],
                    FuelFeedEvent.status == "rejected", FuelFeedEvent.received_at >= week).scalar()
                return {"last_at": at, "detail": {"rejected_7d": int(rejected or 0)}}
            if key == "fuel.wialon":
                row = db.query(FuelConnector).filter_by(**_scope(tenant), kind="wialon").first()
                if row is None:
                    return {"last_at": None, "detail": {"configured": False}}
                return {"last_at": row.last_sync_at,
                        "detail": {"configured": True, "status": row.status, "error": row.last_error, "enabled": bool(row.enabled)}}
        if module == "dispatch":
            from app.models.dispatch_imports import DispatchImportBatch
            from app.models.dispatch_records import DispatchDelay, DispatchTrip

            if key == "dispatch.trips":
                return {"last_at": _latest(db, DispatchTrip, DispatchTrip.loaded_at, tenant, DispatchTrip.status != "void")}
            if key == "dispatch.delays":
                return {"last_at": _latest(db, DispatchDelay, DispatchDelay.started_at, tenant, DispatchDelay.status != "void")}
            if key == "dispatch.imports":
                return {"last_at": _latest(db, DispatchImportBatch, DispatchImportBatch.imported_at, tenant)}
    except Exception:  # a module whose tables are not there yet
        db.rollback()
        return {"last_at": None, "detail": {"unavailable": True}}
    return {"last_at": None}


DEFAULT_DUE_TIME = "10:00"
DEFAULT_DUE_DAY = 5
_CLOCK = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _due_clock(value: Optional[str]) -> time:
    match = _CLOCK.match(str(value or DEFAULT_DUE_TIME))
    return time(int(match.group(1)), int(match.group(2))) if match else time(10, 0)


def local_now(now) -> datetime:
    """A moment in site time. A bare date means the end of that day."""

    if isinstance(now, datetime):
        return as_utc(now).astimezone(SITE_ZONE)
    return datetime.combine(now, time(23, 59), tzinfo=SITE_ZONE)


def _next_month(first: date) -> date:
    return (first.replace(day=1) + timedelta(days=32)).replace(day=1)


def _prev_month(first: date) -> date:
    return (first.replace(day=1) - timedelta(days=1)).replace(day=1)


def due_state(expected: str, last_day: Optional[date], now, due_time: Optional[str] = DEFAULT_DUE_TIME,
              due_day: Optional[int] = DEFAULT_DUE_DAY) -> dict:
    """
    Whether a source's next report is late (v2, due times).

    Daily: the report for day D is due on D+1 at due_time.
    Monthly: the report for month M is due on day due_day of M+1 at due_time.
    `period` is the first late report (a day, or a month as YYYY-MM): one
    late-report email is sent per period. A source that never sent
    anything is not "late" here; it is "never".
    """

    local = local_now(now)
    clock = _due_clock(due_time)
    today = local.date()
    calm = {"late": False, "days_late": None, "period": None, "due_at": None}
    if last_day is None or expected not in ("daily", "monthly"):
        return calm
    if expected == "daily":
        newest_due = today - timedelta(days=1 if local.time() >= clock else 2)
        if last_day >= newest_due:
            nxt = last_day + timedelta(days=1)
            return {**calm, "days_late": 0, "due_at": datetime.combine(nxt + timedelta(days=1), clock, tzinfo=SITE_ZONE)}
        first_missing = last_day + timedelta(days=1)
        return {"late": True, "days_late": (newest_due - last_day).days, "period": first_missing.isoformat(),
                "due_at": datetime.combine(first_missing + timedelta(days=1), clock, tzinfo=SITE_ZONE)}
    day_no = max(1, min(28, int(due_day or DEFAULT_DUE_DAY)))
    this_month = today.replace(day=1)
    due_now = datetime.combine(this_month.replace(day=day_no), clock, tzinfo=SITE_ZONE)
    newest_due = _prev_month(this_month) if local >= due_now else _prev_month(_prev_month(this_month))
    last_month = last_day.replace(day=1)
    if last_month >= newest_due:
        due_next = _next_month(_next_month(last_month)).replace(day=day_no)
        return {**calm, "days_late": 0, "due_at": datetime.combine(due_next, clock, tzinfo=SITE_ZONE)}
    first_missing = _next_month(last_month)
    due_date = _next_month(first_missing).replace(day=day_no)
    return {"late": True, "days_late": max(0, (today - due_date).days), "period": first_missing.isoformat()[:7],
            "due_at": datetime.combine(due_date, clock, tzinfo=SITE_ZONE)}


def _status(row: DataSource, last_day: Optional[date], arrival: dict, now) -> tuple[str, Optional[int], dict]:
    detail = arrival.get("detail") or {}
    if detail.get("status") == "error":
        return "error", None, {}
    if last_day is None:
        state = "never" if row.expected != "none" or detail.get("configured") is not False else "off"
        return state, None, {}
    due = due_state(row.expected, last_day, now, row.due_time, row.due_day)
    return ("late" if due["late"] else "ok"), due["days_late"], due


def serialize_source(db: Session, tenant: dict, row: DataSource, now) -> dict:
    """`now` is a moment (or a bare date, meaning the end of that day)."""

    module, kind, _ = SOURCES[row.key]
    arrival = _arrival(db, tenant, row.key)
    last_at = as_utc(arrival.get("last_at")) if isinstance(arrival.get("last_at"), datetime) else None
    last_day = arrival.get("last_day") or (last_at.astimezone(SITE_ZONE).date() if last_at else None)
    status, days_late, due = _status(row, last_day, arrival, now)
    return {
        "id": row.id,
        "key": row.key,
        "module": module,
        "kind": kind,
        "expected": row.expected,
        "owner_name": row.owner_name,
        "owner_user_id": row.owner_user_id,
        "note": row.note,
        "due_time": row.due_time or DEFAULT_DUE_TIME,
        "due_day": row.due_day or DEFAULT_DUE_DAY,
        "alert_enabled": row.alert_enabled is not False,
        "last_day": iso(last_day),
        "last_at": iso(last_at),
        "status": status,
        "days_late": days_late,
        "late_period": due.get("period"),
        "due_at": iso(due.get("due_at")),
        "detail": arrival.get("detail") or {},
    }


def update_source(db: Session, tenant: dict, source_id: int, data, user) -> DataSource:
    row = db.query(DataSource).filter_by(**_scope(tenant), id=source_id).first()
    if row is None:
        raise error("source_missing", "Source not found", 404)
    values = data.model_dump(exclude_unset=True)
    if "expected" in values:
        if values["expected"] not in EXPECTED:
            raise error("expected_invalid", "Choose daily, monthly or none")
        row.expected = values["expected"]
    if "owner_name" in values:
        row.owner_name = (values["owner_name"] or "").strip()[:255] or None
    if "owner_user_id" in values:
        row.owner_user_id = values["owner_user_id"]
    if "note" in values:
        row.note = (values["note"] or "").strip()[:300] or None
    if values.get("due_time") is not None:
        if not _CLOCK.match(values["due_time"]):
            raise error("due_time_invalid", "Use HH:MM, for example 10:00")
        row.due_time = values["due_time"]
    if values.get("due_day") is not None:
        if not 1 <= int(values["due_day"]) <= 28:
            raise error("due_day_invalid", "Choose a day from 1 to 28")
        row.due_day = int(values["due_day"])
    if values.get("alert_enabled") is not None:
        row.alert_enabled = bool(values["alert_enabled"])
    row.updated_by_name = user_name(user)
    db.commit()
    db.refresh(row)
    return row


# ------------------------------------------------------------
# Month quality
# ------------------------------------------------------------

def dataset_quality(db: Session, tenant: dict, ds, month: date, today: date, expected_every: str = "daily") -> dict:
    """Daily: days expected from the first report ever (or the 1st) to
    yesterday. Monthly: one report, due once the month is over."""

    first, last = month_bounds(month)
    started = ds_mod.first_day(db, tenant, ds)
    if expected_every == "monthly":
        base = {"dataset": ds.key, "every": "monthly", "started": iso(started)}
        if started is None:
            return {**base, "expected": 0, "present": 0, "missing": [], "score": None}
        has_report = bool(ds_mod.present_days(db, tenant, ds, first, last))
        if last >= today and not has_report:
            return {**base, "expected": 0, "present": 0, "missing": [], "score": None}  # not due yet
        return {**base, "expected": 1, "present": int(has_report), "missing": [] if has_report else [first.isoformat()],
                "score": 100.0 if has_report else 0.0}
    end = min(last, today - timedelta(days=1))
    if started is None:
        return {"dataset": ds.key, "every": "daily", "expected": 0, "present": 0, "missing": [], "score": None, "started": None}
    begin = max(first, started)
    if end < begin:
        return {"dataset": ds.key, "every": "daily", "expected": 0, "present": 0, "missing": [], "score": None, "started": iso(started)}
    expected = [begin + timedelta(days=i) for i in range((end - begin).days + 1)]
    present = ds_mod.present_days(db, tenant, ds, begin, end)
    missing = [d for d in expected if d not in present]
    return {
        "dataset": ds.key,
        "every": "daily",
        "expected": len(expected),
        "present": len(expected) - len(missing),
        "missing": [d.isoformat() for d in missing],
        "score": round((len(expected) - len(missing)) / len(expected) * 100, 1),
        "started": iso(started),
    }


def _fuel_quality(db: Session, tenant: dict, month: date, now: datetime) -> Optional[dict]:
    try:
        from app.services.fuel import quality_service

        q = quality_service.month_quality(db, tenant, month, now)
        return {"records": q["records"], "passing_pct": q["passing_pct"], "needs_review": q["needs_review"],
                "missing_dip_days": q["missing_dip_days"]}
    except Exception:
        db.rollback()
        return None


def _dispatch_quality(db: Session, tenant: dict, month: date) -> Optional[dict]:
    try:
        from app.models.dispatch_records import DispatchTrip

        first, last = month_bounds(month)
        rows = (
            db.query(DispatchTrip.status, func.count(DispatchTrip.id))
            .filter(DispatchTrip.company_id == tenant["company_id"], DispatchTrip.mine_id == tenant["mine_id"],
                    DispatchTrip.loaded_at >= day_start_utc(first), DispatchTrip.loaded_at < day_start_utc(last + timedelta(days=1)))
            .group_by(DispatchTrip.status)
            .all()
        )
        counts = {status: int(n) for status, n in rows}
        total = sum(n for status, n in counts.items() if status != "void")
        review = counts.get("needs_review", 0)
        return {"trips": total, "needs_review": review,
                "passing_pct": round((total - review) / total * 100, 1) if total else None}
    except Exception:
        db.rollback()
        return None


def overview(db: Session, tenant: dict, modules: dict, month: date, now: datetime) -> dict:
    today = site_today(now)
    rows = ensure_sources(db, tenant, modules)
    sources = [serialize_source(db, tenant, row, now) for row in rows]
    every = {row.key: row.expected for row in rows}
    quality = [dataset_quality(db, tenant, ds, month, today, every.get(ds.key, "daily")) for ds in ds_mod.enabled(modules)]
    open_issues = (
        db.query(DataIssue.severity, func.count(DataIssue.id))
        .join(DataBatch, DataBatch.id == DataIssue.batch_id)
        .filter(DataIssue.company_id == tenant["company_id"], DataIssue.mine_id == tenant["mine_id"],
                DataIssue.status == "open", DataBatch.status.in_(("draft", "checked")))
        .group_by(DataIssue.severity)
        .all()
    )
    issue_counts = {severity: int(n) for severity, n in open_issues}
    waiting = db.query(func.count(DataBatch.id)).filter(
        DataBatch.company_id == tenant["company_id"], DataBatch.mine_id == tenant["mine_id"],
        DataBatch.status.in_(("draft", "checked"))).scalar()
    return {
        "month": month.isoformat()[:7],
        "today": today.isoformat(),
        "modules": {k: bool(v) for k, v in modules.items()},
        "sources": sources,
        "quality": quality,
        "issues": {"errors": issue_counts.get("error", 0), "warnings": issue_counts.get("warning", 0),
                   "waiting_imports": int(waiting or 0)},
        "fuel": _fuel_quality(db, tenant, month, now) if _on(modules, "fuel") else None,
        "dispatch": _dispatch_quality(db, tenant, month) if _on(modules, "dispatch") else None,
    }


# ------------------------------------------------------------
# Issues and history
# ------------------------------------------------------------

ISSUE_STATUSES = ("open", "accepted", "fixed", "ignored")


def list_issues(db: Session, tenant: dict, status: Optional[str] = None, dataset: Optional[str] = None,
                limit: int = 200) -> list[tuple[DataIssue, Optional[DataBatch]]]:
    query = (
        db.query(DataIssue, DataBatch)
        .outerjoin(DataBatch, DataBatch.id == DataIssue.batch_id)
        .filter(DataIssue.company_id == tenant["company_id"], DataIssue.mine_id == tenant["mine_id"])
    )
    if status:
        query = query.filter(DataIssue.status == status)
    if dataset:
        query = query.filter(DataIssue.dataset == dataset)
    return query.order_by(DataIssue.created_at.desc(), DataIssue.id.desc()).limit(limit).all()


def update_issue(db: Session, tenant: dict, issue_id: int, data, user, now: datetime) -> DataIssue:
    issue = db.query(DataIssue).filter_by(**_scope(tenant), id=issue_id).first()
    if issue is None:
        raise error("issue_missing", "Issue not found", 404)
    values = data.model_dump(exclude_unset=True)
    if "status" in values and values["status"] != issue.status:
        new = values["status"]
        if new not in ISSUE_STATUSES:
            raise error("status_invalid", "Unknown status")
        # An error is fixed by publishing a corrected file, not by a click.
        if issue.severity == "error" and new in ("accepted", "ignored"):
            raise error("error_needs_fix", "Errors are fixed by uploading a corrected file", 409)
        issue.status = new
        issue.resolved_by_name = user_name(user) if new != "open" else None
        issue.resolved_at = now if new != "open" else None
    if "owner_name" in values:
        issue.owner_name = (values["owner_name"] or "").strip()[:255] or None
    if "note" in values:
        issue.note = (values["note"] or "").strip()[:500] or None
    db.commit()
    db.refresh(issue)
    return issue


def history(db: Session, tenant: dict, dataset: Optional[str] = None, first: Optional[date] = None,
            last: Optional[date] = None, limit: int = 200) -> list[dict]:
    query = (
        db.query(DataRecordVersion, DataBatch)
        .outerjoin(DataBatch, DataBatch.id == DataRecordVersion.batch_id)
        .filter(DataRecordVersion.company_id == tenant["company_id"], DataRecordVersion.mine_id == tenant["mine_id"])
    )
    if dataset:
        query = query.filter(DataRecordVersion.dataset == dataset)
    if first:
        query = query.filter(DataRecordVersion.record_date >= first)
    if last:
        query = query.filter(DataRecordVersion.record_date <= last)
    rows = query.order_by(DataRecordVersion.changed_at.desc(), DataRecordVersion.id.desc()).limit(limit).all()
    return [
        {
            "id": v.id,
            "dataset": v.dataset,
            "record_date": iso(v.record_date),
            "action": v.action,
            "old_values": v.old_values,
            "new_values": v.new_values,
            "changed_by_name": v.changed_by_name,
            "changed_at": iso(v.changed_at),
            "reason": v.reason,
            "batch_id": v.batch_id,
            "batch_filename": b.filename if b else None,
            "batch_status": b.status if b else None,
        }
        for v, b in rows
    ]


# ------------------------------------------------------------
# Master data
# ------------------------------------------------------------

HAUL = "haul_truck"


def master_data(db: Session, tenant: dict, modules: dict) -> dict:
    units = db.query(Equipment).filter_by(**_scope(tenant), is_active=True).order_by(Equipment.code).all()
    by_class: dict[str, int] = {}
    incomplete = []
    for unit in units:
        by_class[unit.equipment_class] = by_class.get(unit.equipment_class, 0) + 1
        missing = []
        if not unit.model:
            missing.append("model")
        if _on(modules, "fuel") and unit.fuel_tank_l is None:
            missing.append("fuel_tank_l")
        if _on(modules, "dispatch"):
            if unit.equipment_class in (HAUL, "excavator", "loader") and not getattr(unit, "dispatch_role", None):
                missing.append("dispatch_role")
            if unit.equipment_class == HAUL and getattr(unit, "nominal_payload_t", None) is None:
                missing.append("nominal_payload_t")
        if missing:
            incomplete.append({"id": unit.id, "code": unit.code, "equipment_class": unit.equipment_class, "missing": missing})
    with_telematics = sum(1 for u in units if u.telematics_ref)

    shifts = [
        {"name": s.shift_name, "start": s.start_time.strftime("%H:%M"), "end": s.end_time.strftime("%H:%M"),
         "source": "core", "active": bool(s.is_active)}
        for s in db.query(ShiftPattern).filter(ShiftPattern.mine_id == tenant["mine_id"]).order_by(ShiftPattern.start_time).all()
    ]
    if _on(modules, "dispatch"):
        try:
            from app.models.dispatch import DispatchShiftPattern

            shifts += [
                {"name": s.name, "start": s.start_time.strftime("%H:%M"), "end": s.end_time.strftime("%H:%M"),
                 "source": "dispatch", "active": bool(s.is_active)}
                for s in db.query(DispatchShiftPattern).filter_by(**_scope(tenant)).order_by(DispatchShiftPattern.sort).all()
            ]
        except Exception:
            db.rollback()

    return {
        "site": {
            "company_name": tenant.get("company_name"),
            "mine_name": tenant.get("mine_name"),
            "mine_type": tenant.get("mine_type"),
            "operation_profile": tenant.get("operation_profile"),
        },
        "equipment": {
            "active": len(units),
            "by_class": by_class,
            "complete": len(units) - len(incomplete),
            "with_telematics": with_telematics,
            "incomplete": incomplete[:100],
        },
        "shifts": shifts,
    }


# ------------------------------------------------------------
# KPI dictionary (one definition per KPI; names live in the app's text)
# ------------------------------------------------------------

KPIS = [
    {"key": "ore_attainment", "module": "core", "dataset": "core.production", "unit": "%", "formula": "ore_actual / ore_plan × 100"},
    {"key": "waste_attainment", "module": "core", "dataset": "core.production", "unit": "%", "formula": "waste_actual / waste_plan × 100"},
    {"key": "material_moved", "module": "core", "dataset": "core.production", "unit": "t", "formula": "ore_actual + waste_actual"},
    {"key": "stripping_ratio", "module": "core", "dataset": "core.production", "unit": "t/t", "formula": "waste_actual / ore_actual"},
    {"key": "availability", "module": "core", "dataset": "core.fleet", "unit": "%", "formula": "availability (daily, as reported)"},
    {"key": "utilization", "module": "core", "dataset": "core.fleet", "unit": "%", "formula": "utilization (daily, as reported)"},
    {"key": "throughput_attainment", "module": "core", "dataset": "core.plant", "unit": "%", "formula": "throughput_actual / throughput_plan × 100"},
    {"key": "recovery", "module": "core", "dataset": "core.plant", "unit": "%", "formula": "recovery (daily, as reported)"},
    {"key": "safety_score", "module": "core", "dataset": "core.safety", "unit": "pts", "formula": "safety_score (0–100, as reported)"},
    {"key": "incident_count", "module": "core", "dataset": "core.safety", "unit": "#", "formula": "Σ incidents"},
    {"key": "fuel_dispensed", "module": "fuel", "dataset": "fuel.fills", "unit": "L", "formula": "Σ fill litres"},
    {"key": "fuel_rate", "module": "fuel", "dataset": "fuel.fills", "unit": "L/h", "formula": "litres since last good reading / hours run"},
    {"key": "fuel_per_tonne", "module": "fuel", "dataset": "fuel.fills", "unit": "L/t", "formula": "haul-truck litres / (ore + waste tonnes)"},
    {"key": "stock_variance", "module": "fuel", "dataset": "fuel.dips", "unit": "%", "formula": "(measured − expected) / throughput × 100"},
    {"key": "trips", "module": "dispatch", "dataset": "dispatch.trips", "unit": "#", "formula": "Σ trips (not void)"},
    {"key": "tonnes_hauled", "module": "dispatch", "dataset": "dispatch.trips", "unit": "t", "formula": "Σ weighed t, else nominal t"},
    {"key": "cycle_time", "module": "dispatch", "dataset": "dispatch.trips", "unit": "min", "formula": "load to next load, same truck"},
    {"key": "delay_hours", "module": "dispatch", "dataset": "dispatch.delays", "unit": "h", "formula": "Σ (ended − started)"},
]


def kpis(modules: dict) -> list[dict]:
    return [k for k in KPIS if _on(modules, k["module"])]
