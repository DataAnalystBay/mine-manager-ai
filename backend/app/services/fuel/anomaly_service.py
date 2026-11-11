"""
Fuel anomalies (Target Design boards 05 and 11).

Detectors look at the last 30 days and return keyed candidates. Each
candidate is upserted by its key, so running detection again never
creates a second case. Run-based kinds (fuel per hour, meter problems,
missing dips) extend the open case for the same machine or tank instead
of opening a new one each day.

When the underlying records are corrected and the condition is gone, an
open case closes itself as "resolved". Closing by a person needs a
reason and evidence (board 11). Nothing here edits fills, dips or stock.

Investigate, never accuse: titles carry a kind and numbers only — no
person is named — and a case can be restricted to Mine Manager and above.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    ROLE_ADMINISTRATOR,
    ROLE_GENERAL_MANAGER,
    ROLE_MINE_MANAGER,
    normalize_role,
)
from app.models.equipment import Equipment
from app.models.fuel import FuelAnomaly, FuelSettings, FuelTankDip, FuelTransaction
from app.services.fuel import consumption, explanations, reconciliation, telematics
from app.services.fuel.common import as_utc, local_date, local_day_bounds, site_zone, user_name
from app.services.fuel.setup_service import get_settings, list_tanks, price_on

logger = logging.getLogger(__name__)

WINDOW_DAYS = 30
STALE_AFTER = timedelta(minutes=15)
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
RUN_KINDS = ("lph_above_baseline", "meter_problem", "missing_dip")
MANAGER_ROLES = {ROLE_MINE_MANAGER, ROLE_GENERAL_MANAGER, ROLE_ADMINISTRATOR}
METER_FLAGS = ("meter_backwards", "meter_not_moving", "meter_broken")

_LAST_RUN: dict[tuple[int, int], datetime] = {}


def _error(code: str, message: str, status_code: int = 422) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def _jsonable(value):
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, datetime):
        return as_utc(value).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def is_manager(user) -> bool:
    return normalize_role(getattr(user, "role", None)) in MANAGER_ROLES


@dataclass
class Candidate:
    kind: str
    key: str
    severity: str
    subject_type: str
    subject_id: Optional[int]
    subject_code: Optional[str]
    params: dict
    evidence: dict
    est_litres: Optional[float]
    rule: str
    first_day: date
    last_day: Optional[date] = None
    extra: dict = field(default_factory=dict)


# ------------------------------------------------------------
# Detectors
# ------------------------------------------------------------

def _stock_variance(db: Session, tenant: dict, now: datetime, days: int) -> list[Candidate]:
    out = []
    for tank in list_tanks(db, tenant, active_only=True):
        entries = [h for h in reconciliation.history(db, tenant, tank.id, days, now) if not h.get("missing")]
        for entry in entries:
            if entry["within_tolerance"]:
                continue
            week = [r for r in entries if 0 <= (entry["date"] - r["date"]).days < 7]
            outside = [r for r in week if not r["within_tolerance"]]
            same_sign = [r for r in outside if (r["variance"] < 0) == (entry["variance"] < 0)]
            pct = entry["variance_pct"] or 0
            tol = entry["tolerance_pct"]
            out.append(Candidate(
                kind="stock_variance",
                key=f"stock_variance:{tank.id}:{entry['closing_dip_id']}",
                severity="high" if abs(pct) >= 2 * tol else "medium",
                subject_type="tank",
                subject_id=tank.id,
                subject_code=tank.code,
                params={
                    "tank": tank.code,
                    "date": entry["date"],
                    "variance": entry["variance"],
                    "variance_pct": entry["variance_pct"],
                    "tolerance": tol,
                },
                evidence={
                    "opening": entry["opening"],
                    "receipts": entry["receipts"],
                    "fills": entry["fills"],
                    "transfers_out": entry["transfers_out"],
                    "transfers_in": entry["transfers_in"],
                    "expected": entry["expected"],
                    "measured": entry["measured"],
                    "variance": entry["variance"],
                    "variance_pct": entry["variance_pct"],
                    "tolerance_pct": tol,
                    "opening_at": entry["opening_at"],
                    "closing_at": entry["closing_at"],
                    "closing_dip_id": entry["closing_dip_id"],
                    "outside_days_7": len(outside),
                    "same_sign_days_7": len(same_sign),
                    "variance_7d": round(sum(r["variance"] for r in week), 1),
                    "series": [
                        {"date": r["date"], "variance_pct": r["variance_pct"]}
                        for r in sorted(week, key=lambda r: r["date"])
                    ],
                },
                est_litres=abs(entry["variance"]),
                rule="stock_tolerance",
                first_day=entry["date"],
            ))
    return out


def _runs(items: list, test) -> list[list]:
    runs, current = [], []
    for item in items:
        if test(item):
            current.append(item)
        else:
            if current:
                runs.append(current)
            current = []
    if current:
        runs.append(current)
    return runs


def _lph(db, tenant, now, days, settings, zone, equipment, fills, baselines) -> list[Candidate]:
    out = []
    alert = float(settings.lph_alert_pct)
    need = int(settings.lph_alert_days)
    today = local_date(now, zone)
    day_list = [today - timedelta(days=offset) for offset in range(days - 1, -1, -1)]

    for unit_id, unit in equipment.items():
        if not unit.is_active or unit.usage_meter == "km":
            continue
        baseline, source = consumption.unit_baseline(unit, baselines)
        if not baseline:
            continue
        unit_fills = fills.get(unit_id, [])
        series = consumption.daily_rates(unit_fills, day_list, zone)
        measured = [d for d in series if d["rate"] is not None and d["hours"]]
        limit = baseline * (1 + alert / 100)
        for run in _runs(measured, lambda d: d["rate"] > limit):
            if len(run) < need:
                continue
            hours = sum(d["hours"] for d in run)
            litres = sum(d["rate"] * d["hours"] for d in run)
            avg = litres / hours
            pct = (avg - baseline) / baseline * 100
            run_days = {d["date"] for d in run}
            in_run = [f for f in unit_fills if local_date(f.at, zone) in run_days]
            per_day = [d["hours"] for d in run]
            out.append(Candidate(
                kind="lph_above_baseline",
                key=f"lph_above_baseline:{unit_id}:{run[0]['date'].isoformat()}",
                severity="high" if pct >= 2 * alert else "medium",
                subject_type="equipment",
                subject_id=unit_id,
                subject_code=unit.code,
                params={
                    "code": unit.code,
                    "pct": round(pct),
                    "since": run[0]["date"],
                    "baseline": baseline,
                    "rate": round(avg, 1),
                    "alert_pct": alert,
                    "alert_days": need,
                },
                evidence={
                    "baseline": baseline,
                    "baseline_source": source,
                    "alert_line": round(limit, 1),
                    "avg_rate": round(avg, 1),
                    "since": run[0]["date"],
                    "last_day": run[-1]["date"],
                    "days": len(run),
                    "fills": len(in_run),
                    "fill_ids": [f.id for f in in_run][:60],
                    "tanks": len({f.tank_id for f in in_run if f.tank_id}),
                    "attendants": len({f.attendant_id for f in in_run if f.attendant_id}),
                    "hours_per_day": round(hours / len(run), 1),
                    "hours_irregular": bool(per_day and min(per_day) > 0 and max(per_day) / min(per_day) > 2.5),
                    "dispatch_same_route": None,
                    "series": [
                        {"date": d["date"], "rate": d["rate"]}
                        for d in series[-14:]
                    ],
                },
                est_litres=round(sum((d["rate"] - baseline) * d["hours"] for d in run), 1),
                rule="lph_alert",
                first_day=run[0]["date"],
                last_day=run[-1]["date"],
            ))
    return out


def _flagged(db: Session, tenant: dict, start: datetime, txn_type: str, flags: tuple[str, ...]) -> list[FuelTransaction]:
    query = db.query(FuelTransaction).filter(
        FuelTransaction.company_id == tenant["company_id"],
        FuelTransaction.mine_id == tenant["mine_id"],
        FuelTransaction.txn_type == txn_type,
        FuelTransaction.status != "void",
        FuelTransaction.occurred_at >= start,
    )
    text_flags = cast(FuelTransaction.flags, String)
    query = query.filter(or_(*[text_flags.like(f'%"{flag}"%') for flag in flags]))
    return query.order_by(FuelTransaction.occurred_at, FuelTransaction.id).all()


def _duplicates(db, tenant, start, settings, zone, equipment) -> list[Candidate]:
    out = []
    window = timedelta(minutes=int(settings.duplicate_window_min))
    for row in _flagged(db, tenant, start, "fill", ("possible_duplicate",)):
        unit = equipment.get(row.equipment_id)
        at = as_utc(row.occurred_at)
        twin = (
            db.query(FuelTransaction)
            .filter(
                FuelTransaction.company_id == tenant["company_id"],
                FuelTransaction.mine_id == tenant["mine_id"],
                FuelTransaction.txn_type == "fill",
                FuelTransaction.status != "void",
                FuelTransaction.equipment_id == row.equipment_id,
                FuelTransaction.id != row.id,
                FuelTransaction.occurred_at >= at - window,
                FuelTransaction.occurred_at <= at,
            )
            .order_by(FuelTransaction.occurred_at.desc())
            .first()
        )
        if twin is None:
            continue  # the other record was voided: nothing left to compare
        minutes = round((at - as_utc(twin.occurred_at)).total_seconds() / 60)
        same_meter = twin.hour_meter is not None and row.hour_meter is not None and float(twin.hour_meter) == float(row.hour_meter)
        code = unit.code if unit else None
        out.append(Candidate(
            kind="possible_duplicate",
            key=f"possible_duplicate:{row.id}",
            severity="medium",
            subject_type="equipment",
            subject_id=row.equipment_id,
            subject_code=code,
            params={"code": code, "date": local_date(at, zone), "litres": float(row.litres), "minutes": minutes},
            evidence={
                "litres": float(row.litres),
                "minutes_apart": minutes,
                "same_meter": same_meter,
                "meter": float(row.hour_meter) if row.hour_meter is not None else None,
                "fill_ids": [twin.id, row.id],
            },
            est_litres=None,
            rule="duplicate_window",
            first_day=local_date(at, zone),
        ))
    return out


def _meter_problems(start, zone, equipment, fills, engine=None) -> list[Candidate]:
    out = []
    engine = engine or {}
    for unit_id, unit_fills in fills.items():
        unit = equipment[unit_id]
        recent = [f for f in unit_fills if f.at >= start]
        engine_hours = engine.get(unit_id, []) if unit.usage_meter != "km" else []
        runs = _runs(recent, lambda f: any(flag in f.flags for flag in METER_FLAGS))
        for run in runs:
            counts = {flag: sum(1 for f in run if flag in f.flags) for flag in METER_FLAGS}
            dominant = max(counts, key=counts.get)
            readings = [f.meter for f in run if f.meter is not None]
            out.append(Candidate(
                kind="meter_problem",
                key=f"meter_problem:{unit_id}:{run[0].id}",
                severity="medium",
                subject_type="equipment",
                subject_id=unit_id,
                subject_code=unit.code,
                params={
                    "code": unit.code,
                    "flag": dominant,
                    "since": local_date(run[0].at, zone),
                    "fills": len(run),
                    "reading": readings[-1] if readings else None,
                },
                evidence={
                    "backwards": counts["meter_backwards"],
                    "not_moving": counts["meter_not_moving"],
                    "broken": counts["meter_broken"],
                    "since": local_date(run[0].at, zone),
                    "last_day": local_date(run[-1].at, zone),
                    "readings": readings[-10:],
                    "fill_ids": [f.id for f in run][:60],
                    # Engine hours from telematics over the same days, when connected.
                    "telematics_hours": telematics.between(engine_hours, run[0].at, run[-1].at),
                },
                est_litres=None,
                rule="meter_flags",
                first_day=local_date(run[0].at, zone),
                last_day=local_date(run[-1].at, zone),
            ))
        # Meter readings that drift from the engine-hours counter.
        compared = telematics.compare([f for f in recent if f.meter is not None], engine_hours) if engine_hours and not runs else None
        if compared and compared["mismatch"]:
            meters = [f.meter for f in recent if f.meter is not None]
            out.append(Candidate(
                kind="meter_problem",
                key=f"meter_problem:{unit_id}:telematics",
                severity="medium",
                subject_type="equipment",
                subject_id=unit_id,
                subject_code=unit.code,
                params={
                    "code": unit.code,
                    "flag": "telematics_mismatch",
                    "since": local_date(compared["from"], zone),
                    "fills": compared["fills"],
                    "reading": meters[-1] if meters else None,
                },
                evidence={
                    "backwards": 0,
                    "not_moving": 0,
                    "broken": 0,
                    "since": local_date(compared["from"], zone),
                    "last_day": local_date(compared["to"], zone),
                    "readings": meters[-10:],
                    "fill_ids": [f.id for f in recent if f.meter is not None][:60],
                    "meter_hours": compared["meter_hours"],
                    "telematics_hours": compared["telematics_hours"],
                    "diff_pct": compared["diff_pct"],
                },
                est_litres=None,
                rule="telematics_mismatch",
                first_day=local_date(compared["from"], zone),
            ))
    return out


def _deliveries(db, tenant, start, settings, zone) -> list[Candidate]:
    out = []
    tol = float(settings.delivery_tolerance_pct)
    tanks = {t.id: t for t in list_tanks(db, tenant)}
    for row in _flagged(db, tenant, start, "delivery", ("delivery_short", "delivery_over")):
        if row.invoiced_l is None or not float(row.invoiced_l):
            continue
        received, invoiced = float(row.litres), float(row.invoiced_l)
        diff = received - invoiced
        pct = round(diff / invoiced * 100, 2)
        tank = tanks.get(row.tank_id)
        at = as_utc(row.occurred_at)
        out.append(Candidate(
            kind="delivery_difference",
            key=f"delivery_difference:{row.id}",
            severity="medium" if abs(pct) >= 2 * tol else "low",
            subject_type="transaction",
            subject_id=row.id,
            subject_code=tank.code if tank else None,
            params={
                "tank": tank.code if tank else None,
                "supplier": row.supplier,
                "date": local_date(at, zone),
                "invoiced": invoiced,
                "received": received,
                "difference": round(diff, 1),
                "difference_pct": pct,
            },
            evidence={
                "invoiced": invoiced,
                "received": received,
                "difference": round(diff, 1),
                "difference_pct": pct,
                "tolerance_pct": tol,
                "temperature": float(row.fuel_temperature_c) if row.fuel_temperature_c is not None else None,
                "reference": row.reference,
                "fill_ids": [row.id],
            },
            est_litres=round(-diff, 1) if diff < 0 else None,
            rule="delivery_tolerance",
            first_day=local_date(at, zone),
        ))
    return out


def _late_entries(db, tenant, start, zone) -> list[Candidate]:
    by_day: dict[date, list[FuelTransaction]] = {}
    for row in _flagged(db, tenant, start, "fill", ("late_entry",)):
        by_day.setdefault(local_date(as_utc(row.occurred_at), zone), []).append(row)
    out = []
    for day, rows in sorted(by_day.items()):
        lates = [
            (as_utc(r.created_at) - as_utc(r.occurred_at)).total_seconds() / 3600
            for r in rows
            if r.created_at is not None
        ]
        out.append(Candidate(
            kind="late_entry",
            key=f"late_entry:{day.isoformat()}",
            severity="low",
            subject_type="day",
            subject_id=None,
            subject_code=None,
            params={"date": day, "count": len(rows)},
            evidence={
                "count": len(rows),
                "max_hours_late": round(max(lates), 1) if lates else None,
                "fill_ids": [r.id for r in rows][:60],
            },
            est_litres=None,
            rule="late_entry_hours",
            first_day=day,
        ))
    return out


def _missing_dips(db, tenant, now, days, zone) -> list[Candidate]:
    out = []
    today = local_date(now, zone)
    window_first = today - timedelta(days=days - 1)
    for tank in list_tanks(db, tenant, active_only=True):
        dips = (
            db.query(FuelTankDip.measured_at)
            .filter(
                FuelTankDip.company_id == tenant["company_id"],
                FuelTankDip.mine_id == tenant["mine_id"],
                FuelTankDip.tank_id == tank.id,
                FuelTankDip.is_void.is_(False),
            )
            .all()
        )
        if not dips:
            continue  # never dipped: a setup step on First day, not an anomaly
        dipped = {local_date(as_utc(d[0]), zone) for d in dips}
        first = max(min(dipped), window_first)
        day_list = [first + timedelta(days=i) for i in range((today - first).days)]  # up to yesterday
        movements = (
            db.query(FuelTransaction.occurred_at)
            .filter(
                FuelTransaction.company_id == tenant["company_id"],
                FuelTransaction.mine_id == tenant["mine_id"],
                FuelTransaction.tank_id == tank.id,
                FuelTransaction.status != "void",
                FuelTransaction.occurred_at >= local_day_bounds(first, zone)[0],
            )
            .all()
        )
        moved_days = {local_date(as_utc(row[0]), zone) for row in movements}
        for run in _runs(day_list, lambda d: d not in dipped):
            moved = sum(1 for d in run if d in moved_days)
            out.append(Candidate(
                kind="missing_dip",
                key=f"missing_dip:{tank.id}:{run[0].isoformat()}",
                severity="low",
                subject_type="tank",
                subject_id=tank.id,
                subject_code=tank.code,
                params={"tank": tank.code, "since": run[0], "days": len(run)},
                evidence={"days": len(run), "since": run[0], "last_day": run[-1], "movements": moved},
                est_litres=None,
                rule="daily_dip",
                first_day=run[0],
                last_day=run[-1],
            ))
    return out


def candidates(db: Session, tenant: dict, now: datetime, days: int = WINDOW_DAYS) -> list[Candidate]:
    settings = get_settings(db, tenant)
    zone = site_zone(settings.timezone)
    today = local_date(now, zone)
    start = local_day_bounds(today - timedelta(days=days - 1), zone)[0]
    end = local_day_bounds(today, zone)[1]

    equipment = consumption.active_equipment(db, tenant)
    fills = consumption.load_fills(db, tenant, start, end, equipment, lookback_days=consumption.BASELINE_DAYS + 5)
    baselines = consumption.class_baselines(fills, equipment, end)

    found: list[Candidate] = []
    for detector in (
        lambda: _stock_variance(db, tenant, now, days),
        lambda: _lph(db, tenant, now, days, settings, zone, equipment, fills, baselines),
        lambda: _duplicates(db, tenant, start, settings, zone, equipment),
        lambda: _meter_problems(start, zone, equipment, fills, telematics.load_hours(db, tenant, start, end)),
        lambda: _deliveries(db, tenant, start, settings, zone),
        lambda: _late_entries(db, tenant, start, zone),
        lambda: _missing_dips(db, tenant, now, days, zone),
    ):
        try:
            found.extend(detector())
        except Exception:  # one broken rule must not hide the others
            db.rollback()
            logger.exception("Fuel anomaly detector failed")
    return found


# ------------------------------------------------------------
# Upsert and auto-resolve
# ------------------------------------------------------------

def _history(row: FuelAnomaly, event: str, now: datetime, by: Optional[str] = None, **extra) -> None:
    entry = {"at": as_utc(now).isoformat(), "event": event}
    if by:
        entry["by"] = by
    entry.update(_jsonable(extra))
    row.history = list(row.history or []) + [entry]


def _price(db: Session, tenant: dict, day: date) -> Optional[float]:
    price = price_on(db, tenant, day)
    return float(price.price_per_l) if price else None


def detect(db: Session, tenant: dict, now: datetime, days: int = WINDOW_DAYS) -> dict:
    """Run every rule, upsert the cases, and resolve the ones whose
    condition is gone. Returns counts."""

    zone = site_zone(get_settings(db, tenant).timezone)
    today = local_date(now, zone)
    window_first = today - timedelta(days=days - 1)
    price = _price(db, tenant, today)

    rows = (
        db.query(FuelAnomaly)
        .filter(FuelAnomaly.company_id == tenant["company_id"], FuelAnomaly.mine_id == tenant["mine_id"])
        .all()
    )
    by_key = {row.key: row for row in rows}
    open_runs: dict[tuple[str, int], list[FuelAnomaly]] = {}
    for row in rows:
        if row.kind in RUN_KINDS and row.status != "closed":
            open_runs.setdefault((row.kind, row.subject_id), []).append(row)

    opened = updated = reopened = resolved = 0
    seen: set[int] = set()

    for cand in candidates(db, tenant, now, days):
        row = by_key.get(cand.key)
        if row is None and cand.kind in RUN_KINDS:
            for existing in open_runs.get((cand.kind, cand.subject_id), []):
                last = (existing.evidence or {}).get("last_day")
                last_day = date.fromisoformat(last) if last else existing.first_day
                # Same run seen through a window that has moved on: the
                # day ranges overlap. A gap means a new run.
                if existing.first_day <= (cand.last_day or cand.first_day) and last_day >= cand.first_day:
                    row = existing
                    break

        est_cost = round(cand.est_litres * price) if cand.est_litres and price else None
        if row is None:
            row = FuelAnomaly(
                company_id=tenant["company_id"],
                mine_id=tenant["mine_id"],
                kind=cand.kind,
                key=cand.key,
                severity=cand.severity,
                status="open",
                subject_type=cand.subject_type,
                subject_id=cand.subject_id,
                subject_code=cand.subject_code,
                params=_jsonable(cand.params),
                evidence=_jsonable(cand.evidence),
                est_litres=cand.est_litres,
                est_cost=est_cost,
                rule=cand.rule,
                first_day=cand.first_day,
                detected_at=now,
                last_seen_at=now,
                visibility="team",
                history=[],
            )
            _history(row, "opened", now)
            db.add(row)
            db.flush()
            by_key[cand.key] = row
            if cand.kind in RUN_KINDS:
                open_runs.setdefault((cand.kind, cand.subject_id), []).append(row)
            opened += 1
            seen.add(row.id)
            continue

        seen.add(row.id)
        if row.status == "closed":
            if row.close_kind != "resolved":
                continue  # a person closed it; the same condition does not reopen it
            row.status = "open"
            row.close_kind = row.close_reason = None
            row.closed_at = None
            _history(row, "reopened", now)
            reopened += 1
        else:
            updated += 1
        row.severity = cand.severity
        row.params = _jsonable(cand.params)
        row.evidence = _jsonable(cand.evidence)
        row.est_litres = cand.est_litres
        row.est_cost = est_cost
        row.first_day = min(row.first_day, cand.first_day)
        row.last_seen_at = now

    for row in rows:
        if row.id in seen or row.status == "closed":
            continue
        if row.first_day < window_first:
            continue  # started before the window: the rules can no longer see all of it
        row.status = "closed"
        row.close_kind = "resolved"
        row.close_reason = "condition_gone"
        row.closed_at = now
        _history(row, "resolved", now)
        resolved += 1

    db.commit()
    _LAST_RUN[(tenant["company_id"], tenant["mine_id"])] = as_utc(now)
    return {"opened": opened, "updated": updated, "reopened": reopened, "resolved": resolved}


def _last_change(db: Session, tenant: dict) -> Optional[datetime]:
    scope_t = (FuelTransaction.company_id == tenant["company_id"], FuelTransaction.mine_id == tenant["mine_id"])
    scope_d = (FuelTankDip.company_id == tenant["company_id"], FuelTankDip.mine_id == tenant["mine_id"])
    scope_s = (FuelSettings.company_id == tenant["company_id"], FuelSettings.mine_id == tenant["mine_id"])
    scope_e = (Equipment.company_id == tenant["company_id"], Equipment.mine_id == tenant["mine_id"])
    values = [
        db.query(func.max(FuelTransaction.updated_at)).filter(*scope_t).scalar(),
        db.query(func.max(FuelTankDip.updated_at)).filter(*scope_d).scalar(),
        db.query(func.max(FuelSettings.updated_at)).filter(*scope_s).scalar(),
        db.query(func.max(Equipment.updated_at)).filter(*scope_e).scalar(),
    ]
    values = [as_utc(v) if isinstance(v, datetime) else None for v in values]
    values = [v for v in values if v is not None]
    return max(values) if values else None


def detect_if_stale(db: Session, tenant: dict, now: datetime, force: bool = False) -> Optional[dict]:
    """Run detection when records changed since the last run, or every
    STALE_AFTER. Cheap to call on every page view."""

    last = _LAST_RUN.get((tenant["company_id"], tenant["mine_id"]))
    if not force and last is not None and as_utc(now) - last < STALE_AFTER:
        changed = _last_change(db, tenant)
        if changed is None or changed <= last:
            return None
    try:
        return detect(db, tenant, now)
    except Exception:
        db.rollback()
        logger.exception("Fuel anomaly detection failed")
        return None


# ------------------------------------------------------------
# Reading
# ------------------------------------------------------------

def _visible(query, user):
    if is_manager(user):
        return query
    return query.filter(FuelAnomaly.visibility != "restricted")


def list_anomalies(db: Session, tenant: dict, user, status: Optional[str] = None, kind: Optional[str] = None) -> list[FuelAnomaly]:
    query = db.query(FuelAnomaly).filter(
        FuelAnomaly.company_id == tenant["company_id"],
        FuelAnomaly.mine_id == tenant["mine_id"],
    )
    query = _visible(query, user)
    if status == "active":
        query = query.filter(FuelAnomaly.status != "closed")
    elif status:
        query = query.filter(FuelAnomaly.status == status)
    if kind:
        query = query.filter(FuelAnomaly.kind == kind)
    rows = query.all()
    rows.sort(key=lambda r: (
        r.status == "closed",
        SEVERITY_ORDER.get(r.severity, 9) if r.status != "closed" else 0,
        -(as_utc(r.closed_at).timestamp() if r.status == "closed" and r.closed_at else as_utc(r.detected_at).timestamp()),
    ))
    return rows


def get_anomaly(db: Session, tenant: dict, anomaly_id: int, user) -> FuelAnomaly:
    query = db.query(FuelAnomaly).filter(
        FuelAnomaly.company_id == tenant["company_id"],
        FuelAnomaly.mine_id == tenant["mine_id"],
        FuelAnomaly.id == anomaly_id,
    )
    row = _visible(query, user).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Anomaly not found")
    return row


def open_counts(db: Session, tenant: dict, user) -> dict:
    rows = list_anomalies(db, tenant, user, status="active")
    counts = {"total": len(rows), "high": 0, "medium": 0, "low": 0}
    for row in rows:
        counts[row.severity] = counts.get(row.severity, 0) + 1
    return counts


def open_lph_cases(db: Session, tenant: dict) -> dict[int, int]:
    rows = (
        db.query(FuelAnomaly.subject_id, FuelAnomaly.id)
        .filter(
            FuelAnomaly.company_id == tenant["company_id"],
            FuelAnomaly.mine_id == tenant["mine_id"],
            FuelAnomaly.kind == "lph_above_baseline",
            FuelAnomaly.status != "closed",
        )
        .all()
    )
    return {subject: anomaly for subject, anomaly in rows}


def serialize(row: FuelAnomaly) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "severity": row.severity,
        "status": row.status,
        "subject_type": row.subject_type,
        "subject_id": row.subject_id,
        "subject_code": row.subject_code,
        "params": row.params or {},
        "est_litres": float(row.est_litres) if row.est_litres is not None else None,
        "est_cost": float(row.est_cost) if row.est_cost is not None else None,
        "rule": row.rule,
        "first_day": row.first_day,
        "detected_at": as_utc(row.detected_at),
        "last_seen_at": as_utc(row.last_seen_at),
        "visibility": row.visibility,
        "close_kind": row.close_kind,
        "close_reason": row.close_reason,
        "close_note": row.close_note,
        "closed_by_name": row.closed_by_name,
        "closed_at": as_utc(row.closed_at) if row.closed_at else None,
    }


def _transaction_record(row: FuelTransaction, codes: dict[int, str], tanks: dict[int, str]) -> dict:
    return {
        "type": "transaction",
        "id": row.id,
        "txn_type": row.txn_type,
        "at": as_utc(row.occurred_at),
        "code": codes.get(row.equipment_id) if row.equipment_id else None,
        "tank_code": tanks.get(row.tank_id),
        "dest_tank_code": tanks.get(row.dest_tank_id) if row.dest_tank_id else None,
        "litres": float(row.litres),
        "meter": float(row.hour_meter) if row.hour_meter is not None else (float(row.odometer) if row.odometer is not None else None),
        "status": row.status,
        "flags": list(row.flags or []),
        "attendant_name": row.attendant_name,
        "supplier": row.supplier,
        "reference": row.reference,
    }


def _dip_record(row: FuelTankDip, tanks: dict[int, str]) -> dict:
    return {
        "type": "dip",
        "id": row.id,
        "at": as_utc(row.measured_at),
        "tank_code": tanks.get(row.tank_id),
        "dip_cm": float(row.dip_cm) if row.dip_cm is not None else None,
        "litres": float(row.litres),
        "measured_by_name": row.measured_by_name,
    }


def records(db: Session, tenant: dict, row: FuelAnomaly) -> list[dict]:
    """The records behind a case: evidence before conclusions."""

    ev = row.evidence or {}
    codes = {e.id: e.code for e in consumption.active_equipment(db, tenant).values()}
    tanks = {t.id: t.code for t in list_tanks(db, tenant)}
    scope = dict(company_id=tenant["company_id"], mine_id=tenant["mine_id"])

    if row.kind == "stock_variance":
        opening_at = datetime.fromisoformat(ev["opening_at"]) if ev.get("opening_at") else None
        closing_at = datetime.fromisoformat(ev["closing_at"]) if ev.get("closing_at") else None
        if not opening_at or not closing_at:
            return []
        dips = (
            db.query(FuelTankDip)
            .filter_by(**scope, tank_id=row.subject_id)
            .filter(FuelTankDip.is_void.is_(False), FuelTankDip.measured_at >= opening_at, FuelTankDip.measured_at <= closing_at)
            .order_by(FuelTankDip.measured_at)
            .all()
        )
        moves = (
            db.query(FuelTransaction)
            .filter_by(**scope)
            .filter(
                (FuelTransaction.tank_id == row.subject_id) | (FuelTransaction.dest_tank_id == row.subject_id),
                FuelTransaction.status != "void",
                FuelTransaction.occurred_at > opening_at,
                FuelTransaction.occurred_at <= closing_at,
            )
            .order_by(FuelTransaction.occurred_at)
            .limit(60)
            .all()
        )
        out = [_dip_record(d, tanks) for d in dips] + [_transaction_record(t, codes, tanks) for t in moves]
        return sorted(out, key=lambda r: r["at"])

    ids = ev.get("fill_ids") or []
    if not ids:
        return []
    rows = (
        db.query(FuelTransaction)
        .filter_by(**scope)
        .filter(FuelTransaction.id.in_(ids))
        .order_by(FuelTransaction.occurred_at)
        .all()
    )
    return [_transaction_record(t, codes, tanks) for t in rows]


def detail(db: Session, tenant: dict, row: FuelAnomaly) -> dict:
    out = serialize(row)
    out["evidence"] = row.evidence or {}
    out["explanation"] = explanations.explain(row.kind, row.evidence or {})
    out["records"] = records(db, tenant, row)
    out["history"] = row.history or []
    out["evidence_refs"] = row.evidence_refs or []
    return out


# ------------------------------------------------------------
# Investigate and close (board 11)
# ------------------------------------------------------------

def start_investigation(db: Session, tenant: dict, anomaly_id: int, user, now: datetime) -> FuelAnomaly:
    row = get_anomaly(db, tenant, anomaly_id, user)
    if row.status == "closed":
        raise _error("anomaly_closed", "This case is already closed", 409)
    if row.status != "investigating":
        row.status = "investigating"
        _history(row, "investigating", now, by=user_name(user))
        db.commit()
        db.refresh(row)
    return row


def close(db: Session, tenant: dict, anomaly_id: int, data, user, now: datetime) -> FuelAnomaly:
    row = get_anomaly(db, tenant, anomaly_id, user)
    if row.status == "closed":
        raise _error("anomaly_closed", "This case is already closed", 409)

    note = (data.note or "").strip()
    if data.kind == "explained":
        if data.reason not in explanations.close_reasons(row.kind):
            raise _error("close_reason_invalid", "Choose a reason from the list")
    elif data.kind == "dismissed":
        if data.reason not in explanations.DISMISS_REASONS:
            raise _error("close_reason_invalid", "Choose a reason from the list")
        if len(note) < 5:
            raise _error("close_note_required", "Say why this case is dismissed")
    else:
        raise _error("close_kind_invalid", "Close as explained or dismissed")

    refs = []
    if data.evidence_refs:
        allowed = {(r["type"], r["id"]) for r in records(db, tenant, row)}
        for ref in data.evidence_refs:
            pair = (ref.type, ref.id)
            if pair not in allowed:
                raise _error("evidence_invalid", "That record is not part of this case")
            refs.append({"type": ref.type, "id": ref.id})
    if data.kind == "explained" and not refs and len(note) < 5:
        raise _error("close_evidence_required", "Add at least one record or a note as evidence")

    visibility = data.visibility or row.visibility or "team"
    if visibility not in ("team", "restricted"):
        raise _error("visibility_invalid", "Unknown visibility")
    if visibility == "restricted" and not is_manager(user):
        raise _error("visibility_forbidden", "Only Mine Manager and above can restrict a case", 403)

    row.status = "closed"
    row.close_kind = data.kind
    row.close_reason = data.reason
    row.close_note = note or None
    row.evidence_refs = refs
    row.visibility = visibility
    row.closed_by_id = getattr(user, "id", None)
    row.closed_by_name = user_name(user)
    row.closed_at = now
    _history(row, data.kind, now, by=user_name(user), reason=data.reason)
    db.commit()
    db.refresh(row)
    return row
