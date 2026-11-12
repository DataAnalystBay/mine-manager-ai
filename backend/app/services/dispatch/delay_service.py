"""
Delays (board 05): start, end, correct, maintenance notice, time model.

Queue and waiting-for-truck are computed from the load log when read
and are never stored, so a trip correction flows through by itself
(decisions T8, T13). Corrections keep the original in a revision.

Functions flush but do not commit (see trip_service).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from fastapi import status
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    DISPATCH_SUPERVISOR_ROLES,
    ROLE_DISPATCHER,
    ROLE_LOAD_CHECKER,
    normalize_role,
)
from app.models.dispatch import DispatchDelayReason, DispatchRoute
from app.models.dispatch_records import (
    DispatchAssignment,
    DispatchDelay,
    DispatchDelayRevision,
    DispatchPlanItem,
    DispatchPlanLoader,
    DispatchShift,
    DispatchTrip,
)
from app.models.equipment import Equipment
from app.schemas.dispatch_records import DelayCorrection
from app.services.dispatch import cycle_reference, plan_service, report_marks, rules, shift_service, trip_service
from app.services.dispatch.common import as_utc, error, iso, scope, user_name


EDITABLE_FIELDS = ("reason_id", "started_at", "ended_at", "note")


def get_delay(db: Session, tenant: dict, delay_id: int) -> DispatchDelay:
    row = db.query(DispatchDelay).filter_by(**scope(tenant), id=delay_id).first()
    if row is None:
        raise error("not_found", "Delay not found", status.HTTP_404_NOT_FOUND)
    return row


def _reason(db: Session, tenant: dict, reason_id: int) -> DispatchDelayReason:
    row = db.query(DispatchDelayReason).filter_by(**scope(tenant), id=reason_id).first()
    if row is None or not row.is_active:
        raise error("reason_not_found", "Delay reason not found or not in use")
    if row.is_computed:
        raise error("computed_reason", "This reason is computed from the load log and cannot be recorded")
    return row


def _may_record(reason: DispatchDelayReason, user) -> bool:
    """Who may record a reason (Setup). Supervisors and above may record any."""

    role = normalize_role(getattr(user, "role", None))
    if role in DISPATCH_SUPERVISOR_ROLES:
        return True
    allowed = set(reason.recorded_by or [])
    if "any" in allowed:
        return True
    return (role == ROLE_DISPATCHER and "dispatcher" in allowed) or (role == ROLE_LOAD_CHECKER and "checker" in allowed)


def start_delay(
    db: Session,
    tenant: dict,
    *,
    equipment_ids: list[int],
    reason_id: int,
    started_at: datetime,
    ended_at: Optional[datetime],
    note: Optional[str],
    source: str,
    user,
    device_id: Optional[str] = None,
    client_uuid: Optional[str] = None,
) -> list[DispatchDelay]:
    """Record a delay: one row per machine, linked by a group id."""

    reason = _reason(db, tenant, reason_id)
    if not _may_record(reason, user):
        raise error("reason_not_allowed", "Your role may not record this reason", status.HTTP_403_FORBIDDEN)
    if reason.note_required and not (note or "").strip():
        raise error("note_required", "This reason needs a note")

    started_at = as_utc(started_at)
    ended_at = as_utc(ended_at) if ended_at is not None else None
    if ended_at is not None and ended_at < started_at:
        raise error("delay_end_before_start", "A delay cannot end before it starts")

    shift = shift_service.shift_at(db, tenant, started_at)
    ids = list(dict.fromkeys(equipment_ids))
    units = db.query(Equipment).filter_by(**scope(tenant)).filter(Equipment.id.in_(ids)).all()
    if len(units) != len(ids):
        raise error("equipment_not_found", "Equipment not found")

    group = str(uuid.uuid4()) if len(ids) > 1 else None
    rows = []
    for position, equipment_id in enumerate(ids):
        open_rows = (
            db.query(DispatchDelay)
            .filter_by(**scope(tenant), equipment_id=equipment_id, ended_at=None)
            .filter(DispatchDelay.status != "void")
            .all()
        )
        for other in open_rows:
            other.flags = [*(f for f in (other.flags or []) if f != rules.FLAG_OVERLAP), rules.FLAG_OVERLAP]
            if other.status == "validated":
                other.status = "needs_review"

        row = DispatchDelay(
            **scope(tenant), shift_id=shift.id, equipment_id=equipment_id, group_uuid=group,
            reason_id=reason.id, category=reason.category, started_at=started_at, ended_at=ended_at,
            source=source, recorded_by_user_id=getattr(user, "id", None), recorded_by_name=user_name(user),
            device_id=device_id,
            # The idempotency id belongs to one row only.
            client_uuid=client_uuid if position == 0 else None,
            status="validated", flags=[], note=note,
        )
        db.add(row)
        rows.append(row)
    db.flush()
    for row in rows:
        report_marks.mark_changed(db, tenant, shift.id, "delay", row.id)
    for equipment_id in ids:
        trip_service.recompute_cycles(db, tenant, shift.id, equipment_id)
    return rows


def end_delay(db: Session, tenant: dict, delay_id: int, ended_at: datetime) -> DispatchDelay:
    row = get_delay(db, tenant, delay_id)
    if row.status == "void":
        raise error("delay_void", "This delay was voided", status.HTTP_409_CONFLICT)
    if row.ended_at is not None:
        raise error("delay_ended", "This delay has already ended", status.HTTP_409_CONFLICT)
    ended_at = as_utc(ended_at)
    if ended_at < as_utc(row.started_at):
        raise error("delay_end_before_start", "A delay cannot end before it starts")
    row.ended_at = ended_at
    db.flush()
    report_marks.mark_changed(db, tenant, row.shift_id, "delay", row.id)
    trip_service.recompute_cycles(db, tenant, row.shift_id, row.equipment_id)
    return row


def _snapshot(row: DispatchDelay) -> dict:
    out = {}
    for key in EDITABLE_FIELDS + ("status", "category", "shift_id"):
        value = getattr(row, key)
        out[key] = as_utc(value).isoformat() if isinstance(value, datetime) else value
    return out


def _revise(db: Session, tenant: dict, row: DispatchDelay, before: dict, reason: str, user, channel: str) -> None:
    revision = DispatchDelayRevision(
        **scope(tenant), delay_id=row.id, reason=reason, before=before, after=_snapshot(row),
        changed_by_user_id=getattr(user, "id", None), changed_by_name=user_name(user), channel=channel,
    )
    db.add(revision)
    db.flush()
    # A change to an approved shift is listed beside the frozen report (D4).
    for shift_id in dict.fromkeys((before.get("shift_id"), row.shift_id)):
        report_marks.mark_changed(db, tenant, shift_id, "delay", row.id, revision.id)


def correct_delay(db: Session, tenant: dict, delay_id: int, data: DelayCorrection, user, channel: str = "web") -> DispatchDelay:
    """Change a delay or void it. A reason is required and the original is kept."""

    row = get_delay(db, tenant, delay_id)
    if row.status == "void":
        raise error("delay_void", "This delay was voided and cannot be changed", status.HTTP_409_CONFLICT)

    before = _snapshot(row)
    old_shift_id = row.shift_id
    if data.void:
        row.status = "void"
    else:
        changes = data.model_dump(exclude_unset=True, exclude={"reason", "void"})
        if not changes:
            raise error("no_changes", "Nothing to change")
        if "started_at" in changes:
            if changes["started_at"] is None:
                raise error("field_required", "started_at cannot be empty")
            changes["started_at"] = as_utc(changes["started_at"])
        if changes.get("ended_at") is not None:
            changes["ended_at"] = as_utc(changes["ended_at"])
        if "reason_id" in changes:
            if changes["reason_id"] is None:
                raise error("field_required", "reason_id cannot be empty")
            row.category = _reason(db, tenant, changes["reason_id"]).category
        for key, value in changes.items():
            setattr(row, key, value)
        if row.ended_at is not None and as_utc(row.ended_at) < as_utc(row.started_at):
            raise error("delay_end_before_start", "A delay cannot end before it starts")
        if "started_at" in changes:
            row.shift_id = shift_service.shift_at(db, tenant, row.started_at).id
        row.status = "corrected"
    db.flush()
    _revise(db, tenant, row, before, data.reason, user, channel)
    trip_service.recompute_cycles(db, tenant, row.shift_id, row.equipment_id)
    if old_shift_id != row.shift_id:
        trip_service.recompute_cycles(db, tenant, old_shift_id, row.equipment_id)
    return row


def notify_maintenance(db: Session, tenant: dict, delay_id: int, now: datetime) -> DispatchDelay:
    """Record that maintenance was told. Email or SMS delivery arrives in D4."""

    row = get_delay(db, tenant, delay_id)
    if row.status == "void":
        raise error("delay_void", "This delay was voided", status.HTTP_409_CONFLICT)
    row.maintenance_notified_at = as_utc(now)
    db.flush()
    return row


def maintenance_ack(
    db: Session,
    tenant: dict,
    delay_id: int,
    by_name: str,
    expected_ready_at: Optional[datetime],
    now: datetime,
) -> DispatchDelay:
    row = get_delay(db, tenant, delay_id)
    if row.status == "void":
        raise error("delay_void", "This delay was voided", status.HTTP_409_CONFLICT)
    row.maintenance_ack_at = as_utc(now)
    row.maintenance_ack_by_name = by_name
    row.expected_ready_at = as_utc(expected_ready_at) if expected_ready_at else None
    db.flush()
    return row


def history(db: Session, tenant: dict, delay_id: int) -> list[dict]:
    get_delay(db, tenant, delay_id)
    rows = (
        db.query(DispatchDelayRevision)
        .filter_by(**scope(tenant), delay_id=delay_id)
        .order_by(DispatchDelayRevision.id)
        .all()
    )
    return [
        {
            "id": r.id, "reason": r.reason, "before": r.before, "after": r.after,
            "changed_by_name": r.changed_by_name, "changed_at": iso(r.changed_at), "channel": r.channel,
        }
        for r in rows
    ]


# ------------------------------------------------------------
# Computed delays and the time model
# ------------------------------------------------------------

def _shift_trips(db: Session, tenant: dict, shift_id: int) -> list[DispatchTrip]:
    return (
        db.query(DispatchTrip)
        .filter_by(**scope(tenant), shift_id=shift_id)
        .filter(DispatchTrip.status != "void")
        .order_by(DispatchTrip.loaded_at, DispatchTrip.id)
        .all()
    )


def _load_times_by_loader(db: Session, tenant: dict, shift: DispatchShift) -> dict[int, Optional[float]]:
    """Minutes one load takes, from the plan's loads per hour."""

    plan = plan_service.published_plan(db, tenant, shift.id)
    if plan is None:
        return {}
    return {
        line.loader_equipment_id: (60.0 / float(line.planned_loads_per_hour) if line.planned_loads_per_hour else None)
        for line in db.query(DispatchPlanLoader).filter_by(**scope(tenant), plan_id=plan.id).all()
    }


def computed_delays(
    db: Session, tenant: dict, shift: DispatchShift, refs=None, *, trips=None, routes=None, load_times=None,
) -> dict:
    """
    Waiting for trucks per loading unit (measured from load gaps) and
    queue per truck (the T8 estimate). None means the load time or
    reference cycle is not known, so it cannot be worked out.

    trips (non-void, by load time), routes and load_times can be passed
    in when the caller already has them (productivity reads a period at once).
    """

    trips = trips if trips is not None else _shift_trips(db, tenant, shift.id)
    load_times = load_times if load_times is not None else _load_times_by_loader(db, tenant, shift)
    routes = routes if routes is not None else {r.id: r for r in db.query(DispatchRoute).filter_by(**scope(tenant)).all()}

    by_loader: dict[int, list[DispatchTrip]] = {}
    for trip in trips:
        by_loader.setdefault(trip.loader_equipment_id, []).append(trip)

    waiting = {}
    for loader_id, rows in by_loader.items():
        waiting[loader_id] = rules.excavator_waiting_minutes(
            [as_utc(t.loaded_at) for t in rows], load_times.get(loader_id)
        )

    # Reference cycle per route: clean cycles over the last 14 shifts (T8).
    refs = refs or cycle_reference.References(db, tenant, shift, routes)

    def reference(route_id: Optional[int]) -> Optional[float]:
        if route_id not in routes:
            return None
        return refs.cycle(route_id)

    def excavator_idle_before(trip: DispatchTrip) -> bool:
        """Did the excavator have an idle gap just before this load?"""

        load_time = load_times.get(trip.loader_equipment_id)
        if load_time is None:
            return False
        rows = by_loader[trip.loader_equipment_id]
        position = rows.index(trip)
        if position == 0:
            return False
        gap = (as_utc(trip.loaded_at) - as_utc(rows[position - 1].loaded_at)).total_seconds() / 60.0
        return gap > load_time * 1.5

    queue: dict[int, float] = {}
    for trip in trips:
        if trip.cycle_min is None or trip.cycle_spans_delay:
            continue
        minutes = rules.estimated_queue_minutes(float(trip.cycle_min), reference(trip.route_id), excavator_idle_before(trip))
        queue[trip.truck_equipment_id] = queue.get(trip.truck_equipment_id, 0.0) + minutes
    return {"waiting": waiting, "queue": queue}


def _trucks_in_shift(db: Session, tenant: dict, shift: DispatchShift) -> set[int]:
    rows = db.query(DispatchAssignment.truck_equipment_id).filter_by(**scope(tenant), shift_id=shift.id).all()
    trucks = {r[0] for r in rows}
    trucks |= {
        r[0] for r in db.query(DispatchTrip.truck_equipment_id)
        .filter_by(**scope(tenant), shift_id=shift.id)
        .filter(DispatchTrip.status != "void")
        .all()
    }
    return trucks


def truck_minutes(
    db: Session, tenant: dict, shift: DispatchShift, now: datetime, *,
    trips=None, assigned_trucks=None, delays=None, plan_items=None, computed=None,
) -> dict[int, dict]:
    """
    Each truck's minutes in a shift so far: total, worked, operating
    (including the estimated queue), planned, technical and the queue on
    its own. The time model and the productivity page both use this.

    The shift's non-void trips, assigned truck ids, non-void delays, the
    published plan's items ([] without a plan) and computed_delays() can
    be passed in when the caller already has them.
    """

    start = as_utc(shift.starts_at)
    end = min(as_utc(now), as_utc(shift.ends_at))
    if trips is not None and assigned_trucks is not None:
        trucks = set(assigned_trucks) | {t.truck_equipment_id for t in trips}
    else:
        trucks = _trucks_in_shift(db, tenant, shift)
    elapsed = max((end - start).total_seconds() / 60.0, 0.0)
    out: dict[int, dict] = {}
    if end <= start:
        return {truck_id: {"total": 0.0, "worked": 0.0, "operating": 0.0, "planned": 0.0, "technical": 0.0, "queue": 0.0}
                for truck_id in trucks}

    if delays is None:
        delays = (
            db.query(DispatchDelay)
            .filter_by(**scope(tenant), shift_id=shift.id)
            .filter(DispatchDelay.status != "void")
            .all()
        )
    if plan_items is not None:
        items = [i for i in plan_items if i.kind in ("planned_delay", "blast")]
    else:
        plan = plan_service.published_plan(db, tenant, shift.id)
        items = []
        if plan is not None:
            items = (
                db.query(DispatchPlanItem)
                .filter_by(**scope(tenant), plan_id=plan.id)
                .filter(DispatchPlanItem.kind.in_(("planned_delay", "blast")))
                .all()
            )
    computed = computed if computed is not None else computed_delays(db, tenant, shift)
    for truck_id in trucks:
        spans = [
            rules.DelaySpan(as_utc(d.started_at), as_utc(d.ended_at) if d.ended_at else None, d.category)
            for d in delays if d.equipment_id == truck_id
        ]
        spans += [
            rules.DelaySpan(as_utc(i.starts_at), as_utc(i.ends_at), "planned")
            for i in items
            if i.starts_at and i.ends_at and (i.scope == "all" or truck_id in (i.equipment_ids or []))
        ]
        minutes = rules.allocate_delay_minutes(spans, start, end)
        room = elapsed - sum(minutes.values())
        queue = min(computed["queue"].get(truck_id, 0.0), max(room, 0.0))
        minutes["operating"] += queue
        out[truck_id] = {
            "total": elapsed,
            "worked": max(elapsed - sum(minutes.values()), 0.0),
            **minutes,
            "queue": queue,
        }
    return out


def time_model(db: Session, tenant: dict, shift: DispatchShift, now: datetime) -> dict:
    """
    Truck time model for a shift so far:
    total = worked + operating + planned + technical (truck-minutes).
    """

    end = min(as_utc(now), as_utc(shift.ends_at))
    trucks = truck_minutes(db, tenant, shift, now)
    total = sum(row["total"] for row in trucks.values())
    sums = {key: sum(row[key] for row in trucks.values()) for key in ("technical", "planned", "operating")}
    queue_total = sum(row["queue"] for row in trucks.values())

    model = rules.time_model(total, sums["operating"], sums["planned"], sums["technical"]) if total > 0 else None
    return {
        "as_of": iso(end),
        "trucks": len(trucks),
        "total": round(total, 1),
        "worked": round(model.worked, 1) if model else None,
        "operating": round(sums["operating"], 1),
        "planned": round(sums["planned"], 1),
        "technical": round(sums["technical"], 1),
        "availability": model.availability if model else None,
        "utilisation": model.utilisation if model else None,
        "queue_estimated": round(queue_total, 1),
    }


def serialize(row: DispatchDelay, names: dict, reasons: dict) -> dict:
    reason = reasons.get(row.reason_id)
    return {
        "id": row.id,
        "kind": "recorded",
        "shift_id": row.shift_id,
        "equipment_id": row.equipment_id,
        "equipment": names.get(row.equipment_id),
        "group_uuid": row.group_uuid,
        "reason_id": row.reason_id,
        "reason": reason.name if reason else None,
        "reason_code": reason.code if reason else None,
        "category": row.category,
        "started_at": iso(row.started_at),
        "ended_at": iso(row.ended_at),
        "source": row.source,
        "recorded_by_name": row.recorded_by_name,
        "status": row.status,
        "flags": row.flags or [],
        "note": row.note,
        "maintenance_notified_at": iso(row.maintenance_notified_at),
        "maintenance_ack_at": iso(row.maintenance_ack_at),
        "maintenance_ack_by_name": row.maintenance_ack_by_name,
        "expected_ready_at": iso(row.expected_ready_at),
    }


def list_delays(
    db: Session,
    tenant: dict,
    *,
    shift_id: Optional[int] = None,
    equipment_id: Optional[int] = None,
    open_only: bool = False,
    include_void: bool = False,
    now: Optional[datetime] = None,
) -> dict:
    """
    Recorded delays, and for one shift also the computed ones, each
    delay's minutes inside the shift so far, and minutes per reason.
    """

    query = db.query(DispatchDelay).filter_by(**scope(tenant))
    if shift_id is not None:
        query = query.filter(DispatchDelay.shift_id == shift_id)
    if equipment_id is not None:
        query = query.filter(DispatchDelay.equipment_id == equipment_id)
    if open_only:
        query = query.filter(DispatchDelay.ended_at.is_(None))
    if not include_void:
        query = query.filter(DispatchDelay.status != "void")
    rows = query.order_by(DispatchDelay.started_at.desc(), DispatchDelay.id.desc()).limit(500).all()

    names = {e.id: e.code for e in db.query(Equipment).filter_by(**scope(tenant)).all()}
    reasons = {r.id: r for r in db.query(DispatchDelayReason).filter_by(**scope(tenant)).all()}
    items = [serialize(r, names, reasons) for r in rows]

    computed_rows = []
    by_reason: list[dict] = []
    if shift_id is not None:
        shift = shift_service.get_shift(db, tenant, shift_id)
        window_start = as_utc(shift.starts_at)
        window_end = min(as_utc(now), as_utc(shift.ends_at)) if now is not None else as_utc(shift.ends_at)
        totals: dict[str, dict] = {}
        for row, item in zip(rows, items):
            minutes = rules.clipped_minutes(
                as_utc(row.started_at), as_utc(row.ended_at) if row.ended_at else None, window_start, window_end
            )
            item["minutes"] = round(minutes, 1)
            if row.status == "void":
                continue
            reason = reasons.get(row.reason_id)
            key = reason.code if reason else str(row.reason_id)
            entry = totals.setdefault(key, {
                "reason_code": key, "reason": reason.name if reason else None,
                "category": row.category, "minutes": 0.0, "computed": False,
            })
            entry["minutes"] += minutes

        computed = computed_delays(db, tenant, shift)
        by_code = {r.code: r for r in reasons.values()}
        for loader_id, minutes in computed["waiting"].items():
            if minutes:
                computed_rows.append({
                    "kind": "computed", "reason_code": "waiting_for_truck",
                    "reason": by_code["waiting_for_truck"].name if "waiting_for_truck" in by_code else None,
                    "category": "operating", "equipment_id": loader_id, "equipment": names.get(loader_id),
                    "minutes": round(minutes, 1), "estimated": False,
                })
        for truck_id, minutes in computed["queue"].items():
            if minutes:
                computed_rows.append({
                    "kind": "computed", "reason_code": "queue",
                    "reason": by_code["queue"].name if "queue" in by_code else None,
                    "category": "operating", "equipment_id": truck_id, "equipment": names.get(truck_id),
                    "minutes": round(minutes, 1), "estimated": True,
                })
        for row in computed_rows:
            entry = totals.setdefault(row["reason_code"], {
                "reason_code": row["reason_code"], "reason": row["reason"],
                "category": "operating", "minutes": 0.0, "computed": True,
            })
            entry["minutes"] += row["minutes"]
        by_reason = sorted(
            ({**entry, "minutes": round(entry["minutes"], 1)} for entry in totals.values() if entry["minutes"] > 0),
            key=lambda entry: -entry["minutes"],
        )
    return {"items": items, "computed": computed_rows, "by_reason": by_reason}
