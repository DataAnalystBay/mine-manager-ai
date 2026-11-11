"""
Trips (board 04): record a load, close it, correct it, review it.

Measurement rules: a trip starts at load and ends at a dump or a
dispatcher confirmation; nominal tonnes come from the load factor valid
on the trip's date; corrections keep the original in a revision.

The add/close/correct functions flush but do not commit, so a router
can commit once and the phone sync can wrap each operation in a
savepoint.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Iterable, Optional

from fastapi import status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.dispatch import DispatchMaterial, DispatchPoint, DispatchRoute
from app.models.dispatch_records import DispatchDelay, DispatchShift, DispatchTrip, DispatchTripRevision
from app.models.equipment import Equipment
from app.schemas.dispatch_records import TripCorrection
from app.services.dispatch import assignment_service, plan_service, report_marks, rules, setup_service, shift_service
from app.services.dispatch.common import as_utc, error, iso, local_date, num, scope, user_name
from app.services.dispatch.defaults import ensure_settings


# Flags set outside the checks below; a re-check keeps them.
_STICKY_FLAGS = {rules.FLAG_CLOCK_ADJUSTED, rules.FLAG_AFTER_APPROVAL}

_CYCLE_FLAGS = {rules.FLAG_CYCLE_BELOW_MIN, rules.FLAG_CYCLE_ABOVE_MAX}

# closed_by when the truck's next load closed the trip (D5-1).
CLOSED_BY_NEXT_LOAD = "next_load"

EDITABLE_FIELDS = (
    "truck_equipment_id",
    "loader_equipment_id",
    "material_id",
    "load_point_id",
    "dump_point_id",
    "route_id",
    "loaded_at",
    "dumped_at",
    "driver_name",
    "note",
)


def get_trip(db: Session, tenant: dict, trip_id: int) -> DispatchTrip:
    row = db.query(DispatchTrip).filter_by(**scope(tenant), id=trip_id).first()
    if row is None:
        raise error("not_found", "Trip not found", status.HTTP_404_NOT_FOUND)
    return row


def _unit(db: Session, tenant: dict, equipment_id: int, what: str) -> Equipment:
    row = db.query(Equipment).filter_by(**scope(tenant), id=equipment_id).first()
    if row is None:
        raise error("equipment_not_found", f"{what} not found")
    return row


def _apply_tonnes(db: Session, tenant: dict, trip: DispatchTrip, truck: Equipment, zone) -> None:
    """Nominal tonnes from the factor valid on the trip's date; None if unset."""

    factor = None
    if truck.model:
        factor = setup_service.factor_for(db, tenant, trip.material_id, truck.model, local_date(trip.loaded_at, zone))
    trip.load_factor_id = factor.id if factor else None
    trip.nominal_t = rules.nominal_tonnes(1, factor.tonnes) if factor else None


def _interval_for(db: Session, tenant: dict, trip: DispatchTrip, settings) -> float:
    if trip.load_point_id is not None:
        point = db.query(DispatchPoint).filter_by(**scope(tenant), id=trip.load_point_id).first()
        if point is not None and point.min_load_interval_min is not None:
            return float(point.min_load_interval_min)
    return float(settings.min_load_interval_min)


def _check_flags(db: Session, tenant: dict, trip: DispatchTrip, settings) -> list[str]:
    """Every flag except the cycle ones, which depend on neighbouring trips."""

    flags = [f for f in (trip.flags or []) if f in _STICKY_FLAGS]
    if trip.nominal_t is None:
        flags.append(rules.FLAG_NO_LOAD_FACTOR)

    # With no plan and no moves there is nothing to compare against.
    if assignment_service.has_any(db, tenant, trip.shift_id):
        assignment = assignment_service.at_time(db, tenant, trip.shift_id, trip.truck_equipment_id, trip.loaded_at)
        if assignment is None or assignment.loader_equipment_id is None:
            flags.append(rules.FLAG_NOT_IN_PLAN)
        elif assignment.loader_equipment_id != trip.loader_equipment_id:
            flags.append(rules.FLAG_ASSIGNMENT_MISMATCH)

    in_delay = (
        db.query(DispatchDelay.id)
        .filter_by(**scope(tenant), equipment_id=trip.truck_equipment_id, category="technical")
        .filter(
            DispatchDelay.status != "void",
            DispatchDelay.started_at <= trip.loaded_at,
            or_(DispatchDelay.ended_at.is_(None), DispatchDelay.ended_at > trip.loaded_at),
        )
        .first()
    )
    if in_delay is not None:
        flags.append(rules.FLAG_EQUIPMENT_IN_DELAY)

    previous = (
        db.query(DispatchTrip)
        .filter_by(**scope(tenant), shift_id=trip.shift_id, truck_equipment_id=trip.truck_equipment_id,
                   loader_equipment_id=trip.loader_equipment_id)
        .filter(DispatchTrip.status != "void", DispatchTrip.loaded_at <= trip.loaded_at, DispatchTrip.id != trip.id)
        .order_by(DispatchTrip.loaded_at.desc())
        .first()
    )
    if previous is not None:
        gap = (as_utc(trip.loaded_at) - as_utc(previous.loaded_at)).total_seconds() / 60.0
        if rules.is_possible_duplicate(gap, _interval_for(db, tenant, trip, settings)):
            flags.append(rules.FLAG_POSSIBLE_DUPLICATE)
    return flags


def recompute_cycles(db: Session, tenant: dict, shift_id: int, truck_id: int) -> None:
    """
    Load-to-load cycles for one truck in one shift. Derived, never
    typed: called on insert, correct and void, and when the truck's
    delays change.
    """

    trips = (
        db.query(DispatchTrip)
        .filter_by(**scope(tenant), shift_id=shift_id, truck_equipment_id=truck_id)
        .filter(DispatchTrip.status != "void")
        .order_by(DispatchTrip.loaded_at, DispatchTrip.id)
        .all()
    )
    delays = (
        db.query(DispatchDelay)
        .filter_by(**scope(tenant), shift_id=shift_id, equipment_id=truck_id)
        .filter(DispatchDelay.status != "void")
        .all()
    )
    routes = {r.id: r for r in db.query(DispatchRoute).filter_by(**scope(tenant)).all()}

    previous = None
    for position, trip in enumerate(trips):
        # Decision D5-1: the truck's next load closes a trip with no dump
        # recorded. Derived like the cycle, so a void of the later load
        # opens it again; a dump or a dispatcher confirmation always wins.
        has_later = position < len(trips) - 1
        if has_later and trip.lifecycle == "open" and trip.closed_by is None:
            trip.lifecycle = "closed"
            trip.closed_by = CLOSED_BY_NEXT_LOAD
        elif not has_later and trip.closed_by == CLOSED_BY_NEXT_LOAD:
            trip.lifecycle = "open"
            trip.closed_by = None

        cycle = None
        spans = False
        if previous is not None:
            start, end = as_utc(previous.loaded_at), as_utc(trip.loaded_at)
            cycle = (end - start).total_seconds() / 60.0
            spans = any(
                as_utc(d.started_at) < end and (d.ended_at is None or as_utc(d.ended_at) > start)
                for d in delays
            )
        trip.prev_trip_id = previous.id if previous is not None else None
        trip.cycle_min = round(cycle, 2) if cycle is not None else None
        trip.cycle_spans_delay = spans

        route = routes.get(trip.route_id)
        flag = rules.cycle_flag(
            cycle,
            float(route.cycle_min_minutes) if route is not None and route.cycle_min_minutes is not None else None,
            float(route.cycle_max_minutes) if route is not None and route.cycle_max_minutes is not None else None,
            spans,
        )
        flags = [f for f in (trip.flags or []) if f not in _CYCLE_FLAGS]
        if flag:
            flags.append(flag)
        trip.flags = flags
        if trip.status == "validated" and rules.needs_review(flags):
            trip.status = "needs_review"
        previous = trip
    db.flush()


def add_trip(
    db: Session,
    tenant: dict,
    *,
    truck_id: int,
    loader_id: int,
    loaded_at: datetime,
    source: str,
    user,
    now: datetime,
    material_id: Optional[int] = None,
    load_point_id: Optional[int] = None,
    dump_point_id: Optional[int] = None,
    route_id: Optional[int] = None,
    driver_name: Optional[str] = None,
    note: Optional[str] = None,
    device_id: Optional[str] = None,
    client_uuid: Optional[str] = None,
    device_loaded_at: Optional[datetime] = None,
    extra_flags: Iterable[str] = (),
) -> DispatchTrip:
    """Record a load: a new open trip. Details default from the assignment and plan."""

    truck = _unit(db, tenant, truck_id, "Truck")
    _unit(db, tenant, loader_id, "Loading unit")
    loaded_at = as_utc(loaded_at)
    shift = shift_service.shift_at(db, tenant, loaded_at)
    settings = ensure_settings(db, tenant)

    assignment = assignment_service.at_time(db, tenant, shift.id, truck_id, loaded_at)
    line = plan_service.line_for(db, tenant, shift.id, loader_id)
    same_loader = assignment is not None and assignment.loader_equipment_id == loader_id

    material = material_id or (assignment.material_id if same_loader else None) or (line.material_id if line else None)
    if material is None:
        raise error("material_required", "Choose the material for this load")
    if db.query(DispatchMaterial.id).filter_by(**scope(tenant), id=material).first() is None:
        raise error("material_not_found", "Material not found")

    seq = (db.query(func.max(DispatchTrip.seq)).filter_by(**scope(tenant), shift_id=shift.id).scalar() or 0) + 1
    trip = DispatchTrip(
        **scope(tenant),
        shift_id=shift.id,
        seq=seq,
        truck_equipment_id=truck_id,
        loader_equipment_id=loader_id,
        load_point_id=load_point_id or (line.load_point_id if line else None),
        material_id=material,
        dump_point_id=dump_point_id or (assignment.dump_point_id if same_loader else None) or (line.dump_point_id if line else None),
        route_id=route_id or (assignment.route_id if same_loader else None) or (line.route_id if line else None),
        driver_name=driver_name,
        assignment_id=assignment.id if assignment is not None else None,
        loaded_at=loaded_at,
        lifecycle="open",
        source=source,
        recorded_by_user_id=getattr(user, "id", None),
        recorded_by_name=user_name(user),
        device_id=device_id,
        client_uuid=client_uuid,
        device_loaded_at=device_loaded_at,
        received_at=as_utc(now),
        status="validated",
        flags=list(extra_flags),
        note=note,
        cycle_spans_delay=False,
    )
    _apply_tonnes(db, tenant, trip, truck, shift_service.zone_for(db, tenant))
    db.add(trip)
    db.flush()

    if shift.status == "approved" and rules.FLAG_AFTER_APPROVAL not in trip.flags:
        trip.flags = [*trip.flags, rules.FLAG_AFTER_APPROVAL]
        report_marks.mark_changed(db, tenant, shift.id, "trip", trip.id)
    trip.flags = _check_flags(db, tenant, trip, settings)
    if rules.needs_review(trip.flags):
        trip.status = "needs_review"
    db.flush()
    recompute_cycles(db, tenant, shift.id, truck_id)
    return trip


def close_trip(
    db: Session,
    tenant: dict,
    trip_id: int,
    now: datetime,
    dumped_at: Optional[datetime] = None,
    confirm: bool = False,
) -> DispatchTrip:
    """End a trip with a dump time, or a dispatcher confirmation without one."""

    trip = get_trip(db, tenant, trip_id)
    if trip.status == "void":
        raise error("trip_void", "This trip was voided", status.HTTP_409_CONFLICT)
    # A trip closed only by the next load can still get its dump time.
    if trip.lifecycle == "closed" and trip.closed_by != CLOSED_BY_NEXT_LOAD:
        raise error("trip_closed", "This trip is already closed", status.HTTP_409_CONFLICT)
    if dumped_at is None and not confirm:
        dumped_at = now
    if dumped_at is not None:
        dumped_at = as_utc(dumped_at)
        if dumped_at < as_utc(trip.loaded_at):
            raise error("dump_before_load", "A dump cannot be before its load")
    trip.dumped_at = dumped_at
    trip.closed_by = "dispatcher_confirm" if confirm else "dump"
    trip.lifecycle = "closed"
    db.flush()
    return trip


def _snapshot(trip: DispatchTrip) -> dict:
    out = {}
    for key in EDITABLE_FIELDS + ("status", "lifecycle", "nominal_t", "load_factor_id", "shift_id"):
        value = getattr(trip, key)
        if isinstance(value, datetime):
            value = as_utc(value).isoformat()
        elif isinstance(value, Decimal):
            value = float(value)
        out[key] = value
    return out


def add_revision(db: Session, tenant: dict, trip: DispatchTrip, before: dict, reason: str, user, channel: str = "web") -> None:
    revision = DispatchTripRevision(
        **scope(tenant), trip_id=trip.id, reason=reason, before=before, after=_snapshot(trip),
        changed_by_user_id=getattr(user, "id", None), changed_by_name=user_name(user), channel=channel,
    )
    db.add(revision)
    db.flush()
    # A change to an approved shift is listed beside the frozen report (D4).
    for shift_id in dict.fromkeys((before.get("shift_id"), trip.shift_id)):
        report_marks.mark_changed(db, tenant, shift_id, "trip", trip.id, revision.id)


def void_trip(db: Session, tenant: dict, trip: DispatchTrip, reason: str, user, channel: str = "web") -> DispatchTrip:
    if trip.status == "void":
        raise error("trip_void", "This trip was voided", status.HTTP_409_CONFLICT)
    before = _snapshot(trip)
    trip.status = "void"
    add_revision(db, tenant, trip, before, reason, user, channel)
    recompute_cycles(db, tenant, trip.shift_id, trip.truck_equipment_id)
    return trip


def correct_trip(
    db: Session,
    tenant: dict,
    trip_id: int,
    data: TripCorrection,
    user,
    channel: str = "web",
) -> DispatchTrip:
    """Change a trip or void it. A reason is required and the original is kept."""

    trip = get_trip(db, tenant, trip_id)
    if trip.status == "void":
        raise error("trip_void", "This trip was voided and cannot be changed", status.HTTP_409_CONFLICT)
    if data.void:
        return void_trip(db, tenant, trip, data.reason, user, channel)

    changes = data.model_dump(exclude_unset=True, exclude={"reason", "void"})
    if not changes:
        raise error("no_changes", "Nothing to change")
    for key in ("truck_equipment_id", "loader_equipment_id", "material_id", "loaded_at"):
        if key in changes and changes[key] is None:
            raise error("field_required", f"{key} cannot be empty")

    before = _snapshot(trip)
    old_shift_id, old_truck_id = trip.shift_id, trip.truck_equipment_id

    if "loaded_at" in changes:
        changes["loaded_at"] = as_utc(changes["loaded_at"])
    if changes.get("dumped_at") is not None:
        changes["dumped_at"] = as_utc(changes["dumped_at"])
    for key, value in changes.items():
        setattr(trip, key, value)
    if trip.dumped_at is not None and as_utc(trip.dumped_at) < as_utc(trip.loaded_at):
        raise error("dump_before_load", "A dump cannot be before its load")

    truck = _unit(db, tenant, trip.truck_equipment_id, "Truck")
    _unit(db, tenant, trip.loader_equipment_id, "Loading unit")
    if "loaded_at" in changes:
        trip.shift_id = shift_service.shift_at(db, tenant, trip.loaded_at).id
    if {"material_id", "truck_equipment_id", "loaded_at"} & set(changes):
        _apply_tonnes(db, tenant, trip, truck, shift_service.zone_for(db, tenant))
    assignment = assignment_service.at_time(db, tenant, trip.shift_id, trip.truck_equipment_id, trip.loaded_at)
    trip.assignment_id = assignment.id if assignment is not None else None
    if "dumped_at" in changes and trip.dumped_at is not None and trip.closed_by in (None, CLOSED_BY_NEXT_LOAD):
        trip.lifecycle = "closed"
        trip.closed_by = "dump"

    trip.flags = _check_flags(db, tenant, trip, ensure_settings(db, tenant))
    trip.status = "corrected"
    db.flush()
    recompute_cycles(db, tenant, trip.shift_id, trip.truck_equipment_id)
    if (old_shift_id, old_truck_id) != (trip.shift_id, trip.truck_equipment_id):
        recompute_cycles(db, tenant, old_shift_id, old_truck_id)
    add_revision(db, tenant, trip, before, data.reason, user, channel)
    return trip


def mark_reviewed(db: Session, tenant: dict, trip_id: int, user, note: Optional[str] = None) -> DispatchTrip:
    """A reviewer confirms a flagged trip is right. Logged as a revision."""

    trip = get_trip(db, tenant, trip_id)
    if trip.status != "needs_review":
        raise error("not_in_review", "This trip is not waiting for review", status.HTTP_409_CONFLICT)
    before = _snapshot(trip)
    trip.status = "validated"
    add_revision(db, tenant, trip, before, note or "Reviewed and confirmed correct", user)
    return trip


# ------------------------------------------------------------
# Reading
# ------------------------------------------------------------

def _lookups(db: Session, tenant: dict) -> dict:
    return {
        "equipment": {e.id: e.code for e in db.query(Equipment).filter_by(**scope(tenant)).all()},
        "materials": {m.id: m.name for m in db.query(DispatchMaterial).filter_by(**scope(tenant)).all()},
        "points": {p.id: p.name for p in db.query(DispatchPoint).filter_by(**scope(tenant)).all()},
        "routes": {r.id: r.code for r in db.query(DispatchRoute).filter_by(**scope(tenant)).all()},
    }


def serialize(trip: DispatchTrip, names: dict) -> dict:
    return {
        "id": trip.id,
        "seq": trip.seq,
        "shift_id": trip.shift_id,
        "truck_equipment_id": trip.truck_equipment_id,
        "truck": names["equipment"].get(trip.truck_equipment_id),
        "loader_equipment_id": trip.loader_equipment_id,
        "loader": names["equipment"].get(trip.loader_equipment_id),
        "material_id": trip.material_id,
        "material": names["materials"].get(trip.material_id),
        "load_point_id": trip.load_point_id,
        "load_point": names["points"].get(trip.load_point_id),
        "dump_point_id": trip.dump_point_id,
        "dump_point": names["points"].get(trip.dump_point_id),
        "route_id": trip.route_id,
        "route": names["routes"].get(trip.route_id),
        "driver_name": trip.driver_name,
        "loaded_at": iso(trip.loaded_at),
        "dumped_at": iso(trip.dumped_at),
        "closed_by": trip.closed_by,
        "lifecycle": trip.lifecycle,
        "nominal_t": num(trip.nominal_t),
        "weighed_t": num(trip.weighed_t),
        "cycle_min": num(trip.cycle_min),
        "cycle_spans_delay": bool(trip.cycle_spans_delay),
        "source": trip.source,
        "recorded_by_name": trip.recorded_by_name,
        "received_at": iso(trip.received_at),
        "import_batch_id": trip.import_batch_id,
        "status": trip.status,
        "flags": trip.flags or [],
        "note": trip.note,
    }


def _filtered(
    db: Session,
    tenant: dict,
    *,
    shift_id: Optional[int] = None,
    loader_id: Optional[int] = None,
    truck_id: Optional[int] = None,
    material_id: Optional[int] = None,
    source: Optional[str] = None,
    q: Optional[str] = None,
):
    base = db.query(DispatchTrip).filter_by(**scope(tenant))
    if shift_id is not None:
        base = base.filter(DispatchTrip.shift_id == shift_id)
    if loader_id is not None:
        base = base.filter(DispatchTrip.loader_equipment_id == loader_id)
    if truck_id is not None:
        base = base.filter(DispatchTrip.truck_equipment_id == truck_id)
    if material_id is not None:
        base = base.filter(DispatchTrip.material_id == material_id)
    if source:
        base = base.filter(DispatchTrip.source == source)
    text = (q or "").strip()
    if text:
        like = f"%{text.replace('%', '').replace('_', '')}%"
        units = [
            r[0] for r in db.query(Equipment.id).filter_by(**scope(tenant)).filter(Equipment.code.ilike(like)).all()
        ]
        conditions = [DispatchTrip.driver_name.ilike(like), DispatchTrip.note.ilike(like)]
        if units:
            conditions += [DispatchTrip.truck_equipment_id.in_(units), DispatchTrip.loader_equipment_id.in_(units)]
        number = text.lstrip("#№ ")
        if number.isdigit():
            conditions.append(DispatchTrip.seq == int(number))
        base = base.filter(or_(*conditions))
    return base


def _tab(base, tab: str):
    live = base.filter(DispatchTrip.status != "void")
    return {
        "open": live.filter(DispatchTrip.lifecycle == "open"),
        "review": live.filter(DispatchTrip.status == "needs_review"),
        "corrected": live.filter(DispatchTrip.status == "corrected"),
        "void": base.filter(DispatchTrip.status == "void"),
    }.get(tab, live)


def list_trips(
    db: Session,
    tenant: dict,
    *,
    shift_id: Optional[int] = None,
    loader_id: Optional[int] = None,
    truck_id: Optional[int] = None,
    material_id: Optional[int] = None,
    source: Optional[str] = None,
    q: Optional[str] = None,
    tab: str = "all",
    page: int = 1,
    page_size: int = 50,
) -> dict:
    base = _filtered(
        db, tenant, shift_id=shift_id, loader_id=loader_id, truck_id=truck_id,
        material_id=material_id, source=source, q=q,
    )
    counts = {key: _tab(base, key).count() for key in ("all", "open", "review", "corrected", "void")}
    query = _tab(base, tab)
    total = query.count()
    rows = (
        query.order_by(DispatchTrip.loaded_at.desc(), DispatchTrip.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    # Nominal tonnes of the live trips; None when any of them has no factor.
    live = _tab(base, "all")
    missing = live.filter(DispatchTrip.nominal_t.is_(None)).count()
    tonnes = live.with_entities(func.sum(DispatchTrip.nominal_t)).scalar()
    names = _lookups(db, tenant)
    return {
        "items": [serialize(r, names) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "counts": counts,
        "nominal_t": float(tonnes) if tonnes is not None and not missing else None,
        "trips_without_factor": missing,
    }


def export_rows(db: Session, tenant: dict, *, tab: str = "all", limit: int = 20_000, **filters) -> list[DispatchTrip]:
    query = _tab(_filtered(db, tenant, **filters), tab)
    return query.order_by(DispatchTrip.loaded_at, DispatchTrip.id).limit(limit).all()


def history(db: Session, tenant: dict, trip_id: int) -> list[dict]:
    get_trip(db, tenant, trip_id)
    rows = (
        db.query(DispatchTripRevision)
        .filter_by(**scope(tenant), trip_id=trip_id)
        .order_by(DispatchTripRevision.id)
        .all()
    )
    return [
        {
            "id": r.id, "reason": r.reason, "before": r.before, "after": r.after,
            "changed_by_name": r.changed_by_name, "changed_at": iso(r.changed_at), "channel": r.channel,
        }
        for r in rows
    ]


def shift_for(db: Session, tenant: dict, trip: DispatchTrip) -> DispatchShift:
    return shift_service.get_shift(db, tenant, trip.shift_id)
