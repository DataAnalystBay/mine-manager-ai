"""
Data health v2 (Target Design v1, board 01): the all-sources grid and the
ranked "to do today" list.

Grid: one row per source, one cell per day (daily sources) or per month
(monthly sources). A cell is
    ok          the report (or any record) for that day arrived in time
    late        it arrived after its due time (Core days written since Phase 1)
    partial     tank dips: some active tanks were not dipped that day
    missing     due time passed and nothing arrived  (missing is not zero)
    waiting     not due yet
    not_started before the source's first report ever
    future      after today
    data / none a "when needed" source: something arrived / nothing (no lateness)

To do: what to fix first, ranked by how much it holds back the trusted
figures: late reports, files waiting with errors or warnings, missing
days this month, tank-dip gaps, sources without an owner.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.data_management import DataBatch, DataRecordVersion
from app.services.data import datasets as ds_mod
from app.services.data import health_service as health
from app.services.data.common import SITE_ZONE, as_utc, day_start_utc, iso, month_bounds

CORE_PREFIX = "core."


def _days(first: date, last: date) -> list[date]:
    return [first + timedelta(days=i) for i in range((last - first).days + 1)] if last >= first else []


def _local(value: datetime) -> date:
    return as_utc(value).astimezone(SITE_ZONE).date()


def _scope_filter(model, tenant: dict):
    return (model.company_id == tenant["company_id"], model.mine_id == tenant["mine_id"])


def _times(db: Session, model, column, tenant: dict, first: date, last: date, *conditions) -> list[datetime]:
    query = db.query(column).filter(*_scope_filter(model, tenant), column >= day_start_utc(first),
                                    column < day_start_utc(last + timedelta(days=1)))
    for condition in conditions:
        query = query.filter(condition)
    return [row[0] for row in query.all() if row[0] is not None]


def _first_time(db: Session, model, column, tenant: dict, *conditions) -> Optional[date]:
    query = db.query(func.min(column)).filter(*_scope_filter(model, tenant))
    for condition in conditions:
        query = query.filter(condition)
    value = query.scalar()
    return _local(value) if value else None


# ------------------------------------------------------------
# What arrived, day by day
# ------------------------------------------------------------

def _record_spec(key: str):
    """(model, time column, extra conditions) for a non-Core source, or None."""

    if key.startswith("fuel."):
        from app.models.fuel import FuelFeedEvent, FuelImportBatch, FuelTankDip, FuelTransaction

        return {
            "fuel.fills": (FuelTransaction, FuelTransaction.occurred_at,
                           (FuelTransaction.txn_type == "fill", FuelTransaction.status != "void")),
            "fuel.dips": (FuelTankDip, FuelTankDip.measured_at, (FuelTankDip.is_void.is_(False),)),
            "fuel.imports": (FuelImportBatch, FuelImportBatch.imported_at, ()),
            "fuel.feed": (FuelFeedEvent, FuelFeedEvent.received_at, ()),
        }.get(key)
    if key.startswith("dispatch."):
        from app.models.dispatch_imports import DispatchImportBatch
        from app.models.dispatch_records import DispatchDelay, DispatchTrip

        return {
            "dispatch.trips": (DispatchTrip, DispatchTrip.loaded_at, (DispatchTrip.status != "void",)),
            "dispatch.delays": (DispatchDelay, DispatchDelay.started_at, (DispatchDelay.status != "void",)),
            "dispatch.imports": (DispatchImportBatch, DispatchImportBatch.imported_at, ()),
        }.get(key)
    return None


def first_seen(db: Session, tenant: dict, key: str) -> Optional[date]:
    try:
        if key.startswith(CORE_PREFIX):
            ds = ds_mod.get_dataset(key)
            return ds_mod.first_day(db, tenant, ds) if ds else None
        if key == "fuel.wialon":
            from app.models.fuel import FuelConnector

            row = db.query(FuelConnector).filter_by(company_id=tenant["company_id"], mine_id=tenant["mine_id"], kind="wialon").first()
            return _local(row.last_sync_at) if row and row.last_sync_at else None
        spec = _record_spec(key)
        if spec is None:
            return None
        model, column, conditions = spec
        return _first_time(db, model, column, tenant, *conditions)
    except Exception:  # a module whose tables are not there yet
        db.rollback()
        return None


def _late_days(db: Session, tenant: dict, key: str, first: date, last: date, due_time: str, due_day: int,
               monthly: bool) -> set[date]:
    """Core days (or months) whose first published version came after the due time."""

    rows = (
        db.query(DataRecordVersion.record_date, func.min(DataRecordVersion.changed_at))
        .filter(*_scope_filter(DataRecordVersion, tenant), DataRecordVersion.dataset == key,
                DataRecordVersion.action == "created", DataRecordVersion.record_date >= first,
                DataRecordVersion.record_date <= last)
        .group_by(DataRecordVersion.record_date)
        .all()
    )
    clock = health._due_clock(due_time)
    late = set()
    for day, first_at in rows:
        if first_at is None:
            continue
        if monthly:
            due_date = health._next_month(day.replace(day=1)).replace(day=max(1, min(28, int(due_day or 5))))
        else:
            due_date = day + timedelta(days=1)
        if as_utc(first_at) > datetime.combine(due_date, clock, tzinfo=SITE_ZONE):
            late.add(day.replace(day=1) if monthly else day)
    return late


def presence(db: Session, tenant: dict, key: str, first: date, last: date) -> dict[date, str]:
    """{day: "present" | "partial"} for one source over [first, last]."""

    try:
        if key.startswith(CORE_PREFIX):
            ds = ds_mod.get_dataset(key)
            return {d: "present" for d in ds_mod.present_days(db, tenant, ds, first, last)} if ds else {}
        if key == "fuel.wialon":
            seen = first_seen(db, tenant, key)
            return {seen: "present"} if seen and first <= seen <= last else {}
        if key == "fuel.dips":
            from app.models.fuel import FuelTankDip
            from app.services.fuel.setup_service import list_tanks

            tanks = {t.id for t in list_tanks(db, tenant, active_only=True)}
            rows = (
                db.query(FuelTankDip.tank_id, FuelTankDip.measured_at)
                .filter(*_scope_filter(FuelTankDip, tenant), FuelTankDip.is_void.is_(False),
                        FuelTankDip.measured_at >= day_start_utc(first),
                        FuelTankDip.measured_at < day_start_utc(last + timedelta(days=1)))
                .all()
            )
            by_day: dict[date, set] = {}
            for tank_id, at in rows:
                by_day.setdefault(_local(at), set()).add(tank_id)
            return {d: ("partial" if tanks and not tanks <= dipped else "present") for d, dipped in by_day.items()}
        spec = _record_spec(key)
        if spec is None:
            return {}
        model, column, conditions = spec
        return {_local(at): "present" for at in _times(db, model, column, tenant, first, last, *conditions)}
    except Exception:  # a module whose tables are not there yet
        db.rollback()
        return {}


# ------------------------------------------------------------
# The grid
# ------------------------------------------------------------

def _months_ending(month: date, count: int = 12) -> list[date]:
    out = [month.replace(day=1)]
    while len(out) < count:
        out.insert(0, health._prev_month(out[0]))
    return out


def _daily_row(db: Session, tenant: dict, row, shown: dict, first: date, last: date, local: datetime) -> dict:
    today = local.date()
    started = first_seen(db, tenant, row.key)
    present = presence(db, tenant, row.key, first, last)
    late = _late_days(db, tenant, row.key, first, last, row.due_time, row.due_day, False) if row.key.startswith(CORE_PREFIX) else set()
    clock = health._due_clock(row.due_time)
    cells = []
    for day in _days(first, last):
        if row.expected == "none":
            state = "data" if day in present else ("future" if day > today else "none")
        elif day > today:
            state = "future"
        elif day in present:
            state = "partial" if present[day] == "partial" else ("late" if day in late else "ok")
        elif started is None or day < started:
            state = "not_started"
        else:
            due = datetime.combine(day + timedelta(days=1), clock, tzinfo=SITE_ZONE)
            state = "missing" if local >= due else "waiting"
        cells.append(state)
    counted = [c for c in cells if c in ("ok", "late", "partial", "missing")]
    off = shown["status"] == "off" or (row.expected == "none" and started is None)
    return {
        **_head(row, shown),
        "mode": "off" if off else "cells",
        "cells": [] if off else cells,
        "present": sum(1 for c in counted if c != "missing"),
        "expected_count": len(counted) if row.expected != "none" else None,
        "started": iso(started),
    }


def _monthly_row(db: Session, tenant: dict, row, shown: dict, months: list[date], local: datetime) -> dict:
    today = local.date()
    started = first_seen(db, tenant, row.key)
    first, last = months[0], month_bounds(months[-1])[1]
    present_months = {d.replace(day=1) for d in presence(db, tenant, row.key, first, last)}
    late = _late_days(db, tenant, row.key, first, last, row.due_time, row.due_day, True) if row.key.startswith(CORE_PREFIX) else set()
    clock = health._due_clock(row.due_time)
    day_no = max(1, min(28, int(row.due_day or 5)))
    cells = []
    for month in months:
        if month > today.replace(day=1):
            state = "future"
        elif month in present_months:
            state = "late" if month in late else "ok"
        elif started is None or month < started.replace(day=1):
            state = "not_started"
        else:
            due = datetime.combine(health._next_month(month).replace(day=day_no), clock, tzinfo=SITE_ZONE)
            state = "missing" if local >= due else "waiting"
        cells.append(state)
    counted = [c for c in cells if c in ("ok", "late", "missing")]
    return {
        **_head(row, shown),
        "mode": "cells",
        "cells": cells,
        "present": sum(1 for c in counted if c != "missing"),
        "expected_count": len(counted),
        "started": iso(started),
    }


def _head(row, shown: dict) -> dict:
    return {
        "key": row.key,
        "module": shown["module"],
        "kind": shown["kind"],
        "expected": row.expected,
        "owner_name": row.owner_name,
        "owner_user_id": row.owner_user_id,
        "status": shown["status"],
        "days_late": shown["days_late"],
        "due_time": shown["due_time"],
        "due_day": shown["due_day"],
        "last_day": shown["last_day"],
        "last_at": shown["last_at"],
    }


def grid(db: Session, tenant: dict, modules: dict, first: date, last: date, now) -> dict:
    """Daily sources over [first, last]; monthly sources over the 12 months ending with `last`."""

    local = health.local_now(now)
    months = _months_ending(last)
    daily, monthly = [], []
    for row in health.ensure_sources(db, tenant, modules):
        shown = health.serialize_source(db, tenant, row, now)
        if row.expected == "monthly":
            monthly.append(_monthly_row(db, tenant, row, shown, months, local))
        else:
            daily.append(_daily_row(db, tenant, row, shown, first, last, local))
    return {
        "first": first.isoformat(),
        "last": last.isoformat(),
        "today": local.date().isoformat(),
        "days": [d.isoformat() for d in _days(first, last)],
        "months": [m.isoformat()[:7] for m in months],
        "daily": daily,
        "monthly": monthly,
    }


# ------------------------------------------------------------
# To do today
# ------------------------------------------------------------

def _href(key: Optional[str]) -> str:
    return f"/app/data/imports?dataset={key}" if key and key.startswith(CORE_PREFIX) else "/app/data/imports"


def todo(db: Session, tenant: dict, modules: dict, now, *, user=None, scope: str = "site", manager: bool = True) -> list[dict]:
    """Ranked items: the biggest effect on the trusted figures first."""

    local = health.local_now(now)
    today = local.date()
    items: list[dict] = []
    rows = health.ensure_sources(db, tenant, modules)
    shown = {row.key: health.serialize_source(db, tenant, row, now) for row in rows}

    for key, s in shown.items():
        if s["status"] == "late":
            items.append({"kind": "late", "rank": 100 + min(int(s["days_late"] or 0), 50), "source": key,
                          "period": s["late_period"], "days_late": s["days_late"], "due_at": s["due_at"],
                          "owner_name": s["owner_name"], "owner_user_id": s["owner_user_id"], "href": _href(key)})

    waiting = (
        db.query(DataBatch)
        .filter(*_scope_filter(DataBatch, tenant), DataBatch.status.in_(("draft", "checked")))
        .order_by(DataBatch.created_at.desc())
        .limit(20)
        .all()
    )
    for batch in waiting:
        summary = batch.summary or {}
        errors, warnings = int(summary.get("errors") or 0), int(summary.get("warnings") or 0)
        if not errors and not warnings:
            continue
        items.append({"kind": "errors" if errors else "warnings", "rank": 90 if errors else 80, "source": batch.dataset,
                      "batch_id": batch.id, "filename": batch.filename, "errors": errors, "warnings": warnings,
                      "owner_name": batch.created_by_name, "owner_user_id": batch.created_by_user_id,
                      "href": f"/app/data/imports?batch={batch.id}"})

    month = today.replace(day=1)
    for ds in ds_mod.enabled(modules):
        s = shown.get(ds.key)
        if s is None or s["expected"] != "daily":
            continue
        quality = health.dataset_quality(db, tenant, ds, month, today, "daily")
        days = [d for d in quality["missing"] if d != s["late_period"]]
        if days:
            items.append({"kind": "missing", "rank": 60, "source": ds.key, "days": days,
                          "owner_name": s["owner_name"], "owner_user_id": s["owner_user_id"], "href": _href(ds.key)})

    if "fuel.dips" in shown:
        fuel = health._fuel_quality(db, tenant, month, as_utc(now) if isinstance(now, datetime) else local)
        if fuel and fuel.get("missing_dip_days"):
            s = shown["fuel.dips"]
            items.append({"kind": "dips", "rank": 50, "source": "fuel.dips", "count": fuel["missing_dip_days"],
                          "owner_name": s["owner_name"], "owner_user_id": s["owner_user_id"], "href": "/app/fuel/tanks"})

    unowned = [k for k, s in shown.items() if s["expected"] != "none" and not s["owner_name"] and not s["owner_user_id"]]
    if unowned and manager:
        items.append({"kind": "unowned", "rank": 30, "sources": unowned, "count": len(unowned),
                      "owner_name": None, "owner_user_id": None, "href": "/app/data/sources"})

    if scope == "mine":
        uid = getattr(user, "id", None)
        items = [i for i in items if (uid is not None and i.get("owner_user_id") == uid) or (manager and i["kind"] == "unowned")]
    items.sort(key=lambda i: -i["rank"])
    return items


# ------------------------------------------------------------
# My work (board 01b): the signed-in person's own list
# ------------------------------------------------------------

def _stats(rows: list[dict]) -> dict:
    cells = [c for row in rows for c in row["cells"]]
    on_time = sum(1 for c in cells if c in ("ok", "partial"))
    late = sum(1 for c in cells if c == "late")
    missing = sum(1 for c in cells if c == "missing")
    return {"on_time": on_time, "late": late, "missing": missing, "expected": on_time + late + missing}


def _recent_imports(db: Session, tenant: dict, user_id) -> list[dict]:
    rows = (
        db.query(DataBatch)
        .filter(*_scope_filter(DataBatch, tenant), DataBatch.created_by_user_id == user_id)
        .order_by(DataBatch.created_at.desc(), DataBatch.id.desc())
        .limit(5)
        .all()
    )
    return [{"id": b.id, "filename": b.filename, "dataset": b.dataset, "status": b.status, "summary": b.summary or {},
             "when": iso(b.published_at or b.created_at)} for b in rows]


def _recent_decisions(db: Session, tenant: dict) -> list[dict]:
    from app.models.data_management import DataSource

    undone = (
        db.query(DataBatch)
        .filter(*_scope_filter(DataBatch, tenant), DataBatch.undone_at.isnot(None))
        .order_by(DataBatch.undone_at.desc())
        .limit(5)
        .all()
    )
    changed = (
        db.query(DataSource)
        .filter(*_scope_filter(DataSource, tenant), DataSource.updated_by_name.isnot(None))
        .order_by(DataSource.updated_at.desc())
        .limit(5)
        .all()
    )
    out = [{"kind": "undone", "file": b.filename, "by": b.undone_by_name, "when": iso(b.undone_at)} for b in undone]
    out += [{"kind": "source", "source": s.key, "by": s.updated_by_name, "when": iso(s.updated_at)} for s in changed]
    out.sort(key=lambda item: item["when"] or "", reverse=True)
    return out[:6]


def my_work(db: Session, tenant: dict, modules: dict, now, *, user, manager: bool) -> dict:
    """
    Superintendent: what is waiting on the reports they own, those sources
    (last 14 days or 12 months), their on-time record this month and their
    recent imports. Mine Manager and above: decisions for the whole site,
    sources to watch, each owner's on-time record this month, and recent
    decisions (undos, source changes). Phase 2 items are not included.
    """

    local = health.local_now(now)
    today = local.date()
    strip = grid(db, tenant, modules, today - timedelta(days=13), today, now)
    month = grid(db, tenant, modules, today.replace(day=1), today, now)
    month_rows = month["daily"] + month["monthly"]
    base = {"days": strip["days"], "months": strip["months"]}
    uid = getattr(user, "id", None)

    if not manager:
        tasks = todo(db, tenant, modules, now, user=user, scope="mine", manager=False)
        mine = [r for r in strip["daily"] + strip["monthly"] if r["owner_user_id"] == uid]
        keys = {r["key"] for r in mine}
        return {**base, "role": "super", "tasks": tasks, "sources": mine,
                "on_time": _stats([r for r in month_rows if r["key"] in keys and r["mode"] == "cells"]),
                "imports": _recent_imports(db, tenant, uid)}

    tasks = todo(db, tenant, modules, now, user=user, scope="site", manager=True)
    watch = [r for r in strip["daily"] + strip["monthly"]
             if r["status"] == "late" or (r["expected"] != "none" and not r["owner_name"] and not r["owner_user_id"])]
    owners: dict[str, list[dict]] = {}
    for row in month_rows:
        if row["mode"] == "cells" and row["expected"] != "none" and row["owner_name"]:
            owners.setdefault(row["owner_name"], []).append(row)
    team = [{"owner_name": name, "sources": [r["key"] for r in rows], **_stats(rows)} for name, rows in sorted(owners.items())]
    return {**base, "role": "manager", "tasks": tasks, "sources": watch, "team": team,
            "site": _stats([r for r in month_rows if r["mode"] == "cells" and r["expected"] != "none"]),
            "recent": _recent_decisions(db, tenant)}
