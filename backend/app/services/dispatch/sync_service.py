"""
Checker phone sync (tech plan section 5).

Every operation is applied exactly once: `dispatch_sync_ops` keeps the
stored response, so a resent batch can never double-count a load. Only
impossible data is rejected; anything doubtful is accepted and flagged
for review, because a count must never be lost. Conflicts are never
resolved silently.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.auth.dependencies import DISPATCH_SUPERVISOR_ROLES, normalize_role
from app.models.dispatch_records import (
    DispatchDelay,
    DispatchDevice,
    DispatchSyncConflict,
    DispatchSyncOp,
    DispatchTrip,
)
from app.models.equipment import Equipment
from app.schemas.dispatch_records import SyncOp, SyncRequest, TripCorrection
from app.services.dispatch import assignment_service, delay_service, rules, shift_service, trip_service
from app.services.dispatch.common import as_utc, error, iso, scope, user_name
from app.services.dispatch.defaults import ensure_settings


# A phone clock further off than this is corrected by the measured offset.
CLOCK_TOLERANCE = timedelta(minutes=2)

# After the clock fix, a time further ahead than this is impossible.
FUTURE_LIMIT = timedelta(minutes=5)


def _touch_device(db: Session, tenant: dict, request: SyncRequest, user, now: datetime) -> DispatchDevice:
    row = db.query(DispatchDevice).filter_by(**scope(tenant), device_id=request.device_id).first()
    if row is None:
        row = DispatchDevice(**scope(tenant), device_id=request.device_id)
        db.add(row)
    row.user_id = getattr(user, "id", None)
    row.user_name = user_name(user)
    row.app_version = request.app_version
    row.last_seen_at = now
    row.pending_reported = request.pending
    if request.ops:
        row.last_sync_at = now
    db.flush()
    return row


def _conflict(db: Session, tenant: dict, op: SyncOp, device_id: str, user, record_type: str, record_id, kind: str, detail: dict) -> DispatchSyncConflict:
    row = DispatchSyncConflict(
        **scope(tenant), op_client_uuid=op.client_uuid, device_id=device_id, user_id=getattr(user, "id", None),
        record_type=record_type, record_id=record_id, kind=kind, detail=detail, status="open",
    )
    db.add(row)
    db.flush()
    return row


def _int(payload: dict, key: str) -> int:
    value = payload.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        raise error("op_malformed", f"{key} is required")
    return value


def _apply_load_create(db, tenant, op: SyncOp, device_id: str, user, when: datetime, now, adjusted: bool, raw: datetime) -> dict:
    truck_id = _int(op.payload, "truck_equipment_id")
    loader_id = _int(op.payload, "loader_equipment_id")
    for equipment_id, what in ((truck_id, "Truck"), (loader_id, "Loading unit")):
        if db.query(Equipment.id).filter_by(**scope(tenant), id=equipment_id).first() is None:
            raise error("equipment_not_found", f"{what} not found at this site")

    settings = ensure_settings(db, tenant)
    shift = shift_service.shift_at(db, tenant, when)

    # The dispatcher may have added this trip by radio while the phone
    # was offline. Exactly one match: link it, no second trip.
    window = timedelta(minutes=settings.radio_match_window_min)
    candidates = (
        db.query(DispatchTrip)
        .filter_by(**scope(tenant), shift_id=shift.id, truck_equipment_id=truck_id, loader_equipment_id=loader_id,
                   source="dispatcher_radio", client_uuid=None)
        .filter(
            DispatchTrip.status != "void",
            DispatchTrip.loaded_at >= when - window,
            DispatchTrip.loaded_at <= when + window,
        )
        .all()
    )
    extra = [rules.FLAG_CLOCK_ADJUSTED] if adjusted else []
    if len(candidates) == 1:
        trip = candidates[0]
        before = trip_service._snapshot(trip)
        trip.client_uuid = op.client_uuid
        trip.device_id = device_id
        trip.device_loaded_at = raw
        trip_service.add_revision(
            db, tenant, trip, before,
            f"Checker phone record {op.client_uuid} matched this radio trip; time kept as entered",
            user, "sync_resolution",
        )
        return {"result": "accepted", "record": {"type": "trip", "id": trip.id}, "linked_to_radio": True}
    if len(candidates) > 1:
        extra.append(rules.FLAG_POSSIBLE_DUPLICATE)

    trip = trip_service.add_trip(
        db, tenant,
        truck_id=truck_id, loader_id=loader_id, loaded_at=when, source="checker_phone", user=user, now=now,
        material_id=op.payload.get("material_id"), dump_point_id=op.payload.get("dump_point_id"),
        note=op.payload.get("note"), device_id=device_id, client_uuid=op.client_uuid, device_loaded_at=raw,
        extra_flags=extra,
    )
    if len(candidates) > 1:
        # _check_flags keeps only its own flags; the ambiguity must stay.
        if rules.FLAG_POSSIBLE_DUPLICATE not in trip.flags:
            trip.flags = [*trip.flags, rules.FLAG_POSSIBLE_DUPLICATE]
        trip.status = "needs_review"
        db.flush()

    if rules.FLAG_ASSIGNMENT_MISMATCH in (trip.flags or []):
        assignment = assignment_service.at_time(db, tenant, trip.shift_id, truck_id, when)
        row = _conflict(
            db, tenant, op, device_id, user, "trip", trip.id, "assignment_mismatch",
            {
                "truck_equipment_id": truck_id,
                "recorded_loader_id": loader_id,
                "assigned_loader_id": assignment.loader_equipment_id if assignment else None,
                "moved_at": iso(assignment.valid_from) if assignment else None,
                "loaded_at": iso(when),
            },
        )
        return {"result": "conflict", "record": {"type": "trip", "id": trip.id}, "conflict_id": row.id,
                "code": "assignment_mismatch"}
    return {"result": "accepted", "record": {"type": "trip", "id": trip.id}}


def _apply_load_undo(db, tenant, op: SyncOp, device_id: str, user, when: datetime) -> dict:
    target = op.payload.get("target_client_uuid")
    if not target:
        raise error("op_malformed", "target_client_uuid is required")
    trip = db.query(DispatchTrip).filter_by(**scope(tenant), client_uuid=target).first()
    if trip is None:
        raise error("target_not_found", "That load is not on the server")

    untouched = trip.status in ("validated", "needs_review")
    if not untouched:
        row = _conflict(
            db, tenant, op, device_id, user, "trip", trip.id, "target_changed",
            {"status": trip.status, "target_client_uuid": target},
        )
        return {"result": "conflict", "record": {"type": "trip", "id": trip.id}, "conflict_id": row.id,
                "code": "target_changed"}

    settings = ensure_settings(db, tenant)
    tapped = as_utc(trip.loaded_at)
    if when - tapped > timedelta(minutes=settings.checker_undo_minutes):
        raise error("undo_window_passed", "The undo time has passed; ask the dispatcher to correct it")

    trip_service.void_trip(db, tenant, trip, "Undone by the checker on the phone", user, "phone_undo")
    return {"result": "accepted", "record": {"type": "trip", "id": trip.id}}


def _apply_delay_start(db, tenant, op: SyncOp, device_id: str, user, when: datetime) -> dict:
    equipment_id = _int(op.payload, "equipment_id")
    if db.query(Equipment.id).filter_by(**scope(tenant), id=equipment_id).first() is None:
        raise error("equipment_not_found", "Equipment not found at this site")
    rows = delay_service.start_delay(
        db, tenant, equipment_ids=[equipment_id], reason_id=_int(op.payload, "reason_id"),
        started_at=when, ended_at=None, note=op.payload.get("note"), source="checker_phone", user=user,
        device_id=device_id, client_uuid=op.client_uuid,
    )
    return {"result": "accepted", "record": {"type": "delay", "id": rows[0].id}}


def _apply_delay_end(db, tenant, op: SyncOp, device_id: str, user, when: datetime) -> dict:
    target = op.payload.get("target_client_uuid")
    delay_id = op.payload.get("delay_id")
    row = None
    if target:
        row = db.query(DispatchDelay).filter_by(**scope(tenant), client_uuid=target).first()
    elif isinstance(delay_id, int):
        row = db.query(DispatchDelay).filter_by(**scope(tenant), id=delay_id).first()
    if row is None:
        raise error("target_not_found", "That delay is not on the server")
    if row.ended_at is not None or row.status == "void":
        conflict = _conflict(
            db, tenant, op, device_id, user, "delay", row.id, "target_changed",
            {"status": row.status, "ended_at": iso(row.ended_at)},
        )
        return {"result": "conflict", "record": {"type": "delay", "id": row.id}, "conflict_id": conflict.id,
                "code": "target_changed"}
    delay_service.end_delay(db, tenant, row.id, when)
    return {"result": "accepted", "record": {"type": "delay", "id": row.id}}


def _apply_conflict_resolve(db, tenant, op: SyncOp, user, now: datetime) -> dict:
    conflict_id = _int(op.payload, "conflict_id")
    choice = op.payload.get("choice")
    conflict = db.query(DispatchSyncConflict).filter_by(**scope(tenant), id=conflict_id).first()
    if conflict is None:
        raise error("target_not_found", "That conflict is not on the server")
    if conflict.status != "open":
        raise error("conflict_resolved", "That conflict is already resolved")
    if conflict.kind != "assignment_mismatch" or conflict.record_type != "trip":
        raise error("conflict_not_resolvable", "This conflict has nothing to choose")
    if choice not in ("keep", "other_truck", "cancel"):
        raise error("op_malformed", "choice must be keep, other_truck or cancel")

    trip = trip_service.get_trip(db, tenant, conflict.record_id)
    if choice == "keep":
        # The original stays; the dispatcher's review list keeps the note.
        before = trip_service._snapshot(trip)
        trip_service.add_revision(
            db, tenant, trip, before, "Checker confirmed the truck loaded here (truck came back)", user, "sync_resolution"
        )
    elif choice == "other_truck":
        truck_id = _int(op.payload, "truck_equipment_id")
        trip_service.correct_trip(
            db, tenant, trip.id,
            TripCorrection(reason="Checker corrected the truck after sync", truck_equipment_id=truck_id),
            user, "sync_resolution",
        )
    else:
        trip_service.void_trip(db, tenant, trip, "Checker: wrong tap, cancelled after sync", user, "sync_resolution")

    conflict.status = "resolved"
    conflict.resolution = choice
    conflict.resolved_by_name = user_name(user)
    conflict.resolved_at = now
    db.flush()
    return {"result": "accepted", "record": {"type": "trip", "id": trip.id}}


def _apply(db, tenant, op: SyncOp, device_id, user, offset: Optional[timedelta], now: datetime) -> dict:
    raw = as_utc(op.device_time)
    when = raw + offset if offset is not None else raw
    if when > now + FUTURE_LIMIT:
        raise error("time_in_future", "This time is in the future")

    if op.type == "load.create":
        return _apply_load_create(db, tenant, op, device_id, user, when, now, offset is not None, raw)
    if op.type == "load.undo":
        return _apply_load_undo(db, tenant, op, device_id, user, when)
    if op.type == "delay.start":
        return _apply_delay_start(db, tenant, op, device_id, user, when)
    if op.type == "delay.end":
        return _apply_delay_end(db, tenant, op, device_id, user, when)
    if op.type == "conflict.resolve":
        return _apply_conflict_resolve(db, tenant, op, user, now)
    if op.type == "shift.close":
        return _apply_shift_close(db, tenant, op, device_id, user, when)
    raise error("op_not_available", f"{op.type} is not available yet")


def _apply_shift_close(db, tenant, op: SyncOp, device_id: str, user, when: datetime) -> dict:
    """The checker's end-of-shift counts (phone M3). A difference is reported, never "fixed"."""

    from app.services.dispatch import report_service

    row, mismatch = report_service.add_close(
        db, tenant, loader_id=_int(op.payload, "loader_equipment_id"), counts=op.payload.get("counts") or {},
        confirmed=bool(op.payload.get("confirmed")), user=user, when=when, device_id=device_id,
        client_uuid=op.client_uuid, note=op.payload.get("handover_note"),
    )
    return {"result": "accepted", "record": {"type": "shift_close", "id": row.id}, "mismatch": mismatch}


def process(db: Session, tenant: dict, request: SyncRequest, user, now: datetime) -> dict:
    """Apply a batch in sequence order; each op in its own savepoint."""

    now = as_utc(now)
    device_id = request.device_id
    device = db.query(DispatchDevice).filter_by(**scope(tenant), device_id=device_id).first()
    role = normalize_role(getattr(user, "role", None))
    if (
        device is not None
        and device.user_id is not None
        and device.user_id != getattr(user, "id", None)
        and role not in DISPATCH_SUPERVISOR_ROLES
    ):
        raise error("device_other_user", "This phone's records belong to another user; sign in as them", 403)

    _touch_device(db, tenant, request, user, now)

    difference = now - as_utc(request.device_now)
    offset = difference if abs(difference) > CLOCK_TOLERANCE else None

    results: list[dict[str, Any]] = []
    for op in sorted(request.ops, key=lambda item: item.seq):
        stored = db.query(DispatchSyncOp).filter_by(**scope(tenant), client_uuid=op.client_uuid).first()
        if stored is not None:
            results.append({**stored.response, "client_uuid": op.client_uuid, "result": "duplicate",
                            "original_result": stored.result})
            continue

        try:
            with db.begin_nested():
                response = _apply(db, tenant, op, device_id, user, offset, now)
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {"code": "rejected", "message": str(exc.detail)}
            response = {"result": "rejected", "code": detail.get("code"), "message": detail.get("message")}

        db.add(DispatchSyncOp(
            **scope(tenant), client_uuid=op.client_uuid, device_id=device_id, user_id=getattr(user, "id", None),
            seq=op.seq, op_type=op.type, device_time=as_utc(op.device_time), received_at=now,
            result=response["result"], response=response,
        ))
        db.flush()
        results.append({**response, "client_uuid": op.client_uuid})

    db.commit()
    return {"server_now": iso(now), "results": results}


def open_conflicts(db: Session, tenant: dict, user, for_everyone: bool = False) -> list[dict]:
    query = db.query(DispatchSyncConflict).filter_by(**scope(tenant), status="open")
    if not for_everyone:
        query = query.filter(DispatchSyncConflict.user_id == getattr(user, "id", None))
    rows = query.order_by(DispatchSyncConflict.id).all()
    return [
        {
            "id": r.id, "kind": r.kind, "record_type": r.record_type, "record_id": r.record_id,
            "detail": r.detail, "created_at": iso(r.created_at),
        }
        for r in rows
    ]
