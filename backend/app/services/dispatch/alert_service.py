"""
Alert rules engine (Setup → alert rules, board 08; alert list on 05/07).

Every rule is a condition on the records of the shift running now. The
engine compares the conditions that hold now with the open alerts:
a new condition raises an alert, a condition that ended clears it.
It is evaluated after every write that can change a condition, when the
alert list is read, and every minute by scripts/dispatch_notifications.py.

Durations come from timestamps in the records, not from how often the
engine runs, so a missed or late run only delays a raise or a clear.

Notifying: an alert whose rule has the email channel is emailed once by
the notifications script. The same issue raised again within
`alert_repeat_minutes` of its last notice is not notified again
(status "suppressed"). Board and sound are what the pages show. SMS is
not connected in the MVP (decision T11). Rules that need GPS (speeding)
never raise until GPS is connected.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.dispatch import DispatchAlertRule, DispatchDelayReason, DispatchRoute
from app.models.dispatch_records import (
    DispatchAssignment,
    DispatchDelay,
    DispatchDevice,
    DispatchPlanLoader,
    DispatchShift,
    DispatchTrip,
)
from app.models.dispatch_reports import DispatchAlert
from app.models.equipment import Equipment
from app.services.dispatch import plan_service, rules, shift_service
from app.services.dispatch.common import as_utc, error, iso, scope, user_name
from app.services.dispatch.defaults import ensure_settings


logger = logging.getLogger(__name__)

# Below this much elapsed working time the forecast is too noisy to judge.
FORECAST_MIN_ELAPSED = 60.0


@dataclass
class Condition:
    rule_key: str
    subject_type: str
    subject_id: str
    label: str
    payload: dict = field(default_factory=dict)


@dataclass
class _Facts:
    """The records the rules read, loaded once per evaluation."""

    shift: DispatchShift
    now: datetime
    equipment: dict
    lines: list
    assignments: list
    history: list
    trips: list
    open_delays: list
    reasons: dict
    routes: dict
    devices: list
    check: Optional[dict]


def _minutes(later: datetime, earlier: datetime) -> float:
    return (as_utc(later) - as_utc(earlier)).total_seconds() / 60.0


def _facts(db: Session, tenant: dict, shift: DispatchShift, now: datetime) -> _Facts:
    plan = plan_service.published_plan(db, tenant, shift.id)
    lines = db.query(DispatchPlanLoader).filter_by(**scope(tenant), plan_id=plan.id).all() if plan is not None else []
    history = (
        db.query(DispatchAssignment)
        .filter_by(**scope(tenant), shift_id=shift.id)
        .order_by(DispatchAssignment.valid_from, DispatchAssignment.id)
        .all()
    )
    in_force = [
        a for a in history
        if as_utc(a.valid_from) <= now and (a.valid_to is None or as_utc(a.valid_to) > now)
    ]
    open_delays = (
        db.query(DispatchDelay)
        .filter_by(**scope(tenant), ended_at=None)
        .filter(DispatchDelay.status != "void", DispatchDelay.started_at <= now)
        .all()
    )
    return _Facts(
        shift=shift,
        now=now,
        equipment={e.id: e for e in db.query(Equipment).filter_by(**scope(tenant)).all()},
        lines=lines,
        assignments=in_force,
        history=history,
        trips=(
            db.query(DispatchTrip)
            .filter_by(**scope(tenant), shift_id=shift.id)
            .filter(DispatchTrip.status != "void")
            .order_by(DispatchTrip.loaded_at, DispatchTrip.id)
            .all()
        ),
        open_delays=open_delays,
        reasons={r.id: r for r in db.query(DispatchDelayReason).filter_by(**scope(tenant)).all()},
        routes={r.id: r for r in db.query(DispatchRoute).filter_by(**scope(tenant)).all()},
        devices=db.query(DispatchDevice).filter_by(**scope(tenant)).all(),
        check=plan_service.check_plan(db, tenant, plan) if plan is not None else None,
    )


def _code(f: _Facts, equipment_id) -> str:
    unit = f.equipment.get(equipment_id)
    return unit.code if unit is not None else str(equipment_id)


def _in_delay(f: _Facts, equipment_id: int) -> bool:
    return any(d.equipment_id == equipment_id for d in f.open_delays)


def _trucks_at(f: _Facts, loader_id: int) -> list[int]:
    return [a.truck_equipment_id for a in f.assignments if a.loader_equipment_id == loader_id]


def _loader_capacity(f: _Facts, line) -> Optional[tuple[float, float]]:
    """(load time, reference cycle) in minutes for a plan line, or None if unknown."""

    if not line.planned_loads_per_hour:
        return None
    route = f.routes.get(line.route_id)
    route_min = float(route.cycle_min_minutes) if route is not None and route.cycle_min_minutes is not None else None
    cycles = [
        float(t.cycle_min) for t in f.trips
        if t.route_id == line.route_id and t.cycle_min is not None and not t.cycle_spans_delay
    ]
    reference = rules.reference_cycle(cycles, route_min)
    if reference is None:
        return None
    return 60.0 / float(line.planned_loads_per_hour), reference


# ------------------------------------------------------------
# Rules
# ------------------------------------------------------------

def _loader_no_trucks(f: _Facts, params: dict) -> list[Condition]:
    limit = float(params.get("minutes", 5))
    out = []
    for line in f.lines:
        loader = line.loader_equipment_id
        if _trucks_at(f, loader) or _in_delay(f, loader):
            continue
        marks = [as_utc(f.shift.starts_at)]
        marks += [as_utc(t.loaded_at) for t in f.trips if t.loader_equipment_id == loader]
        marks += [as_utc(a.valid_to) for a in f.history if a.loader_equipment_id == loader and a.valid_to is not None
                  and as_utc(a.valid_to) <= f.now]
        idle = _minutes(f.now, max(marks))
        if idle >= limit:
            out.append(Condition("loader_no_trucks", "equipment", str(loader), _code(f, loader),
                                 {"minutes": round(idle), "limit": limit}))
    return out


def _too_many_trucks(f: _Facts, params: dict) -> list[Condition]:
    threshold = float(params.get("match_factor", 1.2))
    limit = float(params.get("minutes", 10))
    out = []
    for line in f.lines:
        capacity = _loader_capacity(f, line)
        trucks = _trucks_at(f, line.loader_equipment_id)
        if capacity is None or not trucks:
            continue
        match = rules.match_factor(len(trucks), capacity[0], capacity[1])
        if match is None or match <= threshold:
            continue
        # How long this set of trucks has been at the excavator.
        changes = [as_utc(a.valid_from) for a in f.history if a.loader_equipment_id == line.loader_equipment_id]
        changes += [as_utc(a.valid_to) for a in f.history if a.loader_equipment_id == line.loader_equipment_id
                    and a.valid_to is not None and as_utc(a.valid_to) <= f.now]
        since = max([c for c in changes if c <= f.now] + [as_utc(f.shift.starts_at)])
        held = _minutes(f.now, max(since, as_utc(f.shift.starts_at)))
        if held >= limit:
            out.append(Condition("too_many_trucks", "equipment", str(line.loader_equipment_id),
                                 _code(f, line.loader_equipment_id),
                                 {"match_factor": round(match, 2), "trucks": len(trucks), "limit": threshold,
                                  "minutes": round(held), "estimated": True}))
    return out


def _long_queue(f: _Facts, params: dict) -> list[Condition]:
    limit = float(params.get("trucks", 3))
    out = []
    for line in f.lines:
        capacity = _loader_capacity(f, line)
        trucks = _trucks_at(f, line.loader_equipment_id)
        if capacity is None or not trucks:
            continue
        served = capacity[1] / capacity[0]  # trucks the excavator keeps busy without a queue
        waiting = max(0.0, len(trucks) - served)
        if waiting >= limit:
            out.append(Condition("long_queue", "equipment", str(line.loader_equipment_id),
                                 _code(f, line.loader_equipment_id),
                                 {"trucks_waiting": math.floor(waiting), "limit": limit, "estimated": True}))
    return out


def _open_trip(f: _Facts, params: dict) -> list[Condition]:
    """A truck's last trip has no dump and no later load for too long."""

    limit = float(params.get("minutes", 40))
    latest: dict[int, DispatchTrip] = {}
    for trip in f.trips:
        latest[trip.truck_equipment_id] = trip
    out = []
    for truck_id, trip in latest.items():
        if trip.lifecycle != "open" or _in_delay(f, truck_id):
            continue
        age = _minutes(f.now, trip.loaded_at)
        if age >= limit:
            out.append(Condition("open_trip", "trip", str(trip.id), f"{_code(f, truck_id)} · #{trip.seq}",
                                 {"minutes": round(age), "limit": limit, "truck": _code(f, truck_id)}))
    return out


def _breakdown_not_accepted(f: _Facts, params: dict) -> list[Condition]:
    limit = float(params.get("minutes", 10))
    out = []
    for delay in f.open_delays:
        reason = f.reasons.get(delay.reason_id)
        if delay.category != "technical" or reason is None or not reason.notify_maintenance:
            continue
        if delay.maintenance_ack_at is not None:
            continue
        age = _minutes(f.now, delay.started_at)
        if age >= limit:
            out.append(Condition("breakdown_not_accepted", "delay", str(delay.id), _code(f, delay.equipment_id),
                                 {"minutes": round(age), "limit": limit,
                                  "notified": delay.maintenance_notified_at is not None}))
    return out


def _long_delay(rule_key: str, f: _Facts, params: dict, keep) -> list[Condition]:
    limit = float(params.get("minutes", 120))
    out = []
    for delay in f.open_delays:
        if not keep(delay):
            continue
        age = _minutes(f.now, delay.started_at)
        if age >= limit:
            out.append(Condition(rule_key, "delay", str(delay.id), _code(f, delay.equipment_id),
                                 {"minutes": round(age), "limit": limit}))
    return out


def _checker_silent(f: _Facts, params: dict) -> list[Condition]:
    limit = float(params.get("minutes", 15))
    out = []
    for line in f.lines:
        if not line.checker_user_id:
            continue
        seen = [as_utc(d.last_seen_at) for d in f.devices if d.user_id == line.checker_user_id and d.last_seen_at]
        last = max(seen) if seen else None
        since = max(last, as_utc(f.shift.starts_at)) if last is not None else as_utc(f.shift.starts_at)
        quiet = _minutes(f.now, since)
        if quiet >= limit:
            label = f"{line.checker_name or line.checker_user_id} · {_code(f, line.loader_equipment_id)}"
            out.append(Condition("checker_silent", "user", str(line.checker_user_id), label,
                                 {"minutes": round(quiet), "limit": limit, "never_seen": last is None}))
    return out


def _low_forecast(f: _Facts, params: dict) -> list[Condition]:
    threshold = float(params.get("percent_of_plan", 92))
    if f.check is None:
        return []
    total = (as_utc(f.shift.ends_at) - as_utc(f.shift.starts_at)).total_seconds() / 60.0
    working_total = float(f.check.get("working_hours") or 0) * 60.0
    elapsed = _minutes(min(f.now, as_utc(f.shift.ends_at)), f.shift.starts_at)
    # Planned stoppages are spread over the shift for this estimate.
    elapsed_working = elapsed * (working_total / total) if total else 0.0
    if elapsed_working < FORECAST_MIN_ELAPSED or not working_total:
        return []
    planned_t = f.check.get("total_nominal_t")
    if planned_t and all(t.nominal_t is not None for t in f.trips):
        done, planned, unit = sum(float(t.nominal_t) for t in f.trips), float(planned_t), "t"
    else:
        done, planned, unit = float(len(f.trips)), float(f.check.get("total_trips") or 0), "trips"
    expected = rules.plan_so_far(planned, elapsed_working, working_total)
    if not expected:
        return []
    percent = done / expected * 100.0
    if percent < threshold:
        return [Condition("low_forecast", "shift", str(f.shift.id), "",
                          {"percent": round(percent, 1), "limit": threshold, "done": round(done, 1),
                           "expected": round(expected, 1), "plan": round(planned, 1), "unit": unit})]
    return []


RULES = {
    "loader_no_trucks": _loader_no_trucks,
    "too_many_trucks": _too_many_trucks,
    "long_queue": _long_queue,
    "open_trip": _open_trip,
    "breakdown_not_accepted": _breakdown_not_accepted,
    "long_breakdown": lambda f, p: _long_delay("long_breakdown", f, p, lambda d: d.category == "technical"),
    "long_refuel": lambda f, p: _long_delay(
        "long_refuel", f, p,
        lambda d: getattr(f.reasons.get(d.reason_id), "code", None) == "refuelling",
    ),
    "checker_silent": _checker_silent,
    "low_forecast": _low_forecast,
}


# ------------------------------------------------------------
# Evaluate: raise new alerts, clear ended ones
# ------------------------------------------------------------

def _current_shift(db: Session, tenant: dict, now: datetime) -> Optional[DispatchShift]:
    try:
        return shift_service.shift_at(db, tenant, now)
    except HTTPException:
        return None


def conditions(db: Session, tenant: dict, shift: DispatchShift, now: datetime, rule_rows: list) -> list[Condition]:
    now = as_utc(now)
    if now < as_utc(shift.starts_at) or now >= as_utc(shift.ends_at):
        return []
    facts = _facts(db, tenant, shift, now)
    out: list[Condition] = []
    for rule in rule_rows:
        if not rule.is_active or rule.requires:  # GPS rules wait for GPS (Phase 2)
            continue
        check = RULES.get(rule.rule_key)
        if check is not None:
            out.extend(check(facts, rule.params or {}))
    return out


def evaluate(db: Session, tenant: dict, now: datetime) -> dict:
    """Bring the open alerts in line with the conditions that hold now. Flushes, never commits."""

    now = as_utc(now)
    settings = ensure_settings(db, tenant)
    rule_rows = db.query(DispatchAlertRule).filter_by(**scope(tenant)).all()
    by_key = {r.rule_key: r for r in rule_rows}
    shift = _current_shift(db, tenant, now)
    found = conditions(db, tenant, shift, now, rule_rows) if shift is not None else []

    open_rows = (
        db.query(DispatchAlert)
        .filter_by(**scope(tenant))
        .filter(DispatchAlert.status.in_(("active", "acknowledged")))
        .all()
    )
    existing = {a.dedupe_key: a for a in open_rows}
    repeat = timedelta(minutes=int(settings.alert_repeat_minutes or 15))
    seen: set[str] = set()
    raised = 0
    for condition in found:
        key = f"{condition.rule_key}:{condition.subject_type}:{condition.subject_id}:{shift.id}"
        seen.add(key)
        rule = by_key[condition.rule_key]
        row = existing.get(key)
        if row is not None:
            row.last_seen_at = now
            row.payload = condition.payload
            row.severity = rule.severity
            continue
        notify = "pending" if "email" in (rule.channels or []) else "not_needed"
        if notify == "pending":
            recent = (
                db.query(DispatchAlert.id)
                .filter_by(**scope(tenant), dedupe_key=key)
                .filter(DispatchAlert.last_notified_at.isnot(None), DispatchAlert.last_notified_at > now - repeat)
                .first()
            )
            if recent is not None:
                notify = "suppressed"
        db.add(DispatchAlert(
            **scope(tenant), rule_key=condition.rule_key, shift_id=shift.id, subject_type=condition.subject_type,
            subject_id=condition.subject_id, subject_label=condition.label[:120], dedupe_key=key,
            severity=rule.severity, payload=condition.payload, raised_at=now, last_seen_at=now, status="active",
            notify_status=notify,
        ))
        raised += 1

    cleared = 0
    for key, row in existing.items():
        if key not in seen:
            row.status = "cleared"
            row.cleared_at = now
            if row.notify_status == "pending":
                row.notify_status = "not_needed"
            cleared += 1
    db.flush()
    return {"raised": raised, "cleared": cleared, "open": len(seen)}


def evaluate_quietly(db: Session, tenant: dict, now: datetime) -> None:
    """After a write: an alert failure must never undo the saved record."""

    try:
        evaluate(db, tenant, now)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Dispatch alert evaluation failed for %s", tenant)


# ------------------------------------------------------------
# Reading and acknowledging
# ------------------------------------------------------------

def serialize(row: DispatchAlert, rule: Optional[DispatchAlertRule] = None) -> dict:
    return {
        "id": row.id,
        "rule_key": row.rule_key,
        "shift_id": row.shift_id,
        "subject_type": row.subject_type,
        "subject_id": row.subject_id,
        "subject_label": row.subject_label,
        "severity": row.severity,
        "payload": row.payload or {},
        "status": row.status,
        "raised_at": iso(row.raised_at),
        "last_seen_at": iso(row.last_seen_at),
        "cleared_at": iso(row.cleared_at),
        "acknowledged_at": iso(row.acknowledged_at),
        "acknowledged_by_name": row.acknowledged_by_name,
        "notify_status": row.notify_status,
        "last_notified_at": iso(row.last_notified_at),
        "channels": (rule.channels if rule is not None else []) or [],
    }


SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2, "watch": 3}


def list_alerts(db: Session, tenant: dict, shift_id: Optional[int] = None, state: str = "open", limit: int = 200) -> list[dict]:
    query = db.query(DispatchAlert).filter_by(**scope(tenant))
    if shift_id is not None:
        query = query.filter(DispatchAlert.shift_id == shift_id)
    if state == "open":
        query = query.filter(DispatchAlert.status.in_(("active", "acknowledged")))
    elif state in ("active", "acknowledged", "cleared"):
        query = query.filter(DispatchAlert.status == state)
    rows = query.order_by(DispatchAlert.raised_at.desc(), DispatchAlert.id.desc()).limit(limit).all()
    rule_rows = {r.rule_key: r for r in db.query(DispatchAlertRule).filter_by(**scope(tenant)).all()}
    rows.sort(key=lambda r: (r.status != "active", SEVERITY_ORDER.get(r.severity, 9)))
    return [serialize(r, rule_rows.get(r.rule_key)) for r in rows]


def acknowledge(db: Session, tenant: dict, alert_id: int, user, now: datetime) -> DispatchAlert:
    row = db.query(DispatchAlert).filter_by(**scope(tenant), id=alert_id).first()
    if row is None:
        raise error("not_found", "Alert not found", status.HTTP_404_NOT_FOUND)
    if row.status == "cleared":
        raise error("alert_cleared", "This alert has already cleared", status.HTTP_409_CONFLICT)
    if row.status == "active":
        row.status = "acknowledged"
        row.acknowledged_at = as_utc(now)
        row.acknowledged_by_user_id = getattr(user, "id", None)
        row.acknowledged_by_name = user_name(user)
        if row.notify_status == "pending":
            row.notify_status = "not_needed"
    db.flush()
    return row


def pending_notices(db: Session, tenant: dict) -> list[DispatchAlert]:
    """Active alerts whose email is due: new ones, and failed ones to retry."""

    return (
        db.query(DispatchAlert)
        .filter_by(**scope(tenant), status="active")
        .filter(or_(DispatchAlert.notify_status == "pending", DispatchAlert.notify_status == "failed"))
        .order_by(DispatchAlert.raised_at, DispatchAlert.id)
        .all()
    )
