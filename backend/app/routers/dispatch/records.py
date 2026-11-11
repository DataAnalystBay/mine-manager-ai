"""
Mine Dispatch records API: shifts, plans, assignments, trips, delays and
the phone sync (D2), plus the D3 page helpers (nearby shifts, people,
trip search, Excel exports). Pages 03/04/05 are D3; phone screens D6.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    normalize_role,
    require_dispatch_approver,
    require_dispatch_reader,
    require_dispatch_recorder,
    require_dispatcher,
)
from app.database import get_db
from app.models.dispatch import DispatchDelayReason
from app.models.dispatch_records import DispatchDelay
from app.models.equipment import Equipment
from app.models.user import User
from app.schemas.dispatch_records import (
    AssignmentMove,
    AssignmentPreview,
    DelayCorrection,
    DelayCreate,
    DelayEnd,
    MaintenanceAck,
    PlanCreate,
    PlanUpdate,
    ReviewRequest,
    ShiftCreate,
    SyncRequest,
    TripCorrection,
    TripCreate,
    TripDump,
)
from app.services.audit_log_service import log_audit
from app.services.dispatch import (
    alert_service,
    assignment_service,
    delay_service,
    export_service,
    phone_service,
    plan_service,
    shift_service,
    sync_service,
    trip_service,
)
from app.services.dispatch.common import as_utc, scope, utc_now
from app.services.module_license_service import require_module


logger = logging.getLogger(__name__)

dispatch_tenant = require_module("dispatch")

router = APIRouter(prefix="/api/dispatch", tags=["Mine Dispatch · Records"])


def _audit(db: Session, user: User, action: str, entity_type: str, entity_id, name: str, description: str) -> None:
    try:
        log_audit(
            db=db, company_id=user.company_id, actor_user=user, action=action, entity_type=entity_type,
            entity_id=entity_id, entity_name=name, description=description,
        )
    except Exception:  # an audit failure must not undo a saved record
        logger.exception("Audit log failed for %s %s", action, entity_id)


def _after_write(db: Session, tenant: dict) -> None:
    """Re-check the alert rules after a write (D4). Never undoes the write."""

    alert_service.evaluate_quietly(db, tenant, utc_now())


# ------------------------------------------------------------
# Shifts
# ------------------------------------------------------------

@router.get("/shifts")
def read_shifts(
    on_date: Optional[date] = Query(None, alias="date"),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    now = utc_now()
    rows = shift_service.list_shifts(db, tenant, on_date)
    for row in rows:
        shift_service.refresh_status(row, now)
    db.commit()
    return [shift_service.serialize(db, tenant, r) for r in rows]


@router.get("/shifts/current")
def read_current_shift(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    now = utc_now()
    row = shift_service.shift_at(db, tenant, now)
    shift_service.refresh_status(row, now)
    db.commit()
    return shift_service.serialize(db, tenant, row)


@router.get("/shifts/nearby")
def read_nearby_shifts(
    before: int = Query(2, ge=0, le=6),
    after: int = Query(2, ge=0, le=6),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    """The shift running now and the ones around it, oldest first (shift pickers on 03–05)."""

    now = utc_now()
    rows = shift_service.nearby(db, tenant, now, before, after)
    for row in rows:
        shift_service.refresh_status(row, now)
    db.commit()
    return [
        {**shift_service.serialize(db, tenant, r), "is_current": as_utc(r.starts_at) <= now < as_utc(r.ends_at)}
        for r in rows
    ]


@router.get("/people")
def read_people(
    role: Literal["load checker", "dispatcher"] = Query("load checker"),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_reader),
):
    """Active users with a Dispatch role, for the checker picker on 03."""

    rows = (
        db.query(User)
        .filter(User.company_id == current_user.company_id, User.is_active.is_(True))
        .order_by(User.full_name)
        .all()
    )
    return [{"id": u.id, "name": u.full_name or u.email} for u in rows if normalize_role(u.role) == role]


@router.post("/shifts", status_code=201)
def add_shift(
    data: ShiftCreate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatcher),
):
    row = shift_service.ensure_shift(db, tenant, data.pattern_id, data.shift_date, data.crew_id)
    db.commit()
    return shift_service.serialize(db, tenant, row)


@router.get("/shifts/{shift_id}")
def read_shift(
    shift_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    row = shift_service.get_shift(db, tenant, shift_id)
    shift_service.refresh_status(row, utc_now())
    db.commit()
    return shift_service.serialize(db, tenant, row)


# ------------------------------------------------------------
# Plans
# ------------------------------------------------------------

@router.get("/shifts/{shift_id}/plan")
def read_plan(
    shift_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    shift_service.get_shift(db, tenant, shift_id)
    plan = plan_service.latest_plan(db, tenant, shift_id)
    return plan_service.serialize(db, tenant, plan) if plan is not None else None


@router.post("/shifts/{shift_id}/plan", status_code=201)
def add_plan(
    shift_id: int,
    data: PlanCreate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_approver),
):
    plan = plan_service.create_draft(db, tenant, shift_id, utc_now(), data.copy_from_shift_id)
    db.commit()
    return plan_service.serialize(db, tenant, plan)


@router.put("/plans/{plan_id}")
def save_plan(
    plan_id: int,
    data: PlanUpdate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_approver),
):
    plan = plan_service.save_draft(db, tenant, plan_id, data, utc_now())
    db.commit()
    return plan_service.serialize(db, tenant, plan)


@router.post("/plans/{plan_id}/check")
def check_plan(
    plan_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return plan_service.check_plan(db, tenant, plan_service.get_plan(db, tenant, plan_id))


@router.post("/plans/{plan_id}/publish")
def publish_plan(
    plan_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_approver),
):
    result = plan_service.publish(db, tenant, plan_id, current_user, utc_now())
    db.commit()
    _after_write(db, tenant)
    plan = result["plan"]
    _audit(db, current_user, "PUBLISH_DISPATCH_PLAN", "DISPATCH_PLAN", plan.id, f"Shift {plan.shift_id} v{plan.version}",
           f"Published with {len(result['checks']['warnings'])} warnings")
    return {
        "plan": plan_service.serialize(db, tenant, plan),
        "checks": result["checks"],
        "assignments_created": result["assignments_created"],
    }


@router.post("/plans/{plan_id}/reopen", status_code=201)
def reopen_plan(
    plan_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_approver),
):
    draft = plan_service.reopen(db, tenant, plan_id, utc_now())
    db.commit()
    _audit(db, current_user, "REOPEN_DISPATCH_PLAN", "DISPATCH_PLAN", draft.id, f"Shift {draft.shift_id} v{draft.version}",
           f"New draft from plan {plan_id}")
    return plan_service.serialize(db, tenant, draft)


# ------------------------------------------------------------
# Assignments
# ------------------------------------------------------------

@router.get("/shifts/{shift_id}/assignments")
def read_assignments(
    shift_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    shift_service.get_shift(db, tenant, shift_id)
    return [assignment_service.serialize(r) for r in assignment_service.current(db, tenant, shift_id)]


@router.get("/shifts/{shift_id}/assignments/history")
def read_assignment_history(
    shift_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    shift_service.get_shift(db, tenant, shift_id)
    return [assignment_service.serialize(r) for r in assignment_service.history(db, tenant, shift_id)]


@router.post("/shifts/{shift_id}/assignments", status_code=201)
def move_truck(
    shift_id: int,
    data: AssignmentMove,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatcher),
):
    shift = shift_service.get_shift(db, tenant, shift_id)
    row = assignment_service.move(
        db, tenant, shift, data.truck_equipment_id, data.loader_equipment_id, current_user,
        data.at or utc_now(), data.reason,
    )
    db.commit()
    _after_write(db, tenant)
    code = db.query(Equipment.code).filter_by(**scope(tenant), id=data.truck_equipment_id).scalar()
    _audit(db, current_user, "MOVE_DISPATCH_TRUCK", "DISPATCH_ASSIGNMENT", row.id, code or "truck",
           f"To loader {data.loader_equipment_id}: {data.reason or 'no reason given'}")
    return assignment_service.serialize(row)


@router.post("/shifts/{shift_id}/assignments/preview")
def preview_move(
    shift_id: int,
    data: AssignmentPreview,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatcher),
):
    shift = shift_service.get_shift(db, tenant, shift_id)
    return assignment_service.preview(db, tenant, shift, data.truck_equipment_id, data.loader_equipment_id, utc_now())


# ------------------------------------------------------------
# Trips
# ------------------------------------------------------------

def _trip_response(db: Session, tenant: dict, trip) -> dict:
    return trip_service.serialize(trip, trip_service._lookups(db, tenant))


@router.get("/trips")
def read_trips(
    shift_id: Optional[int] = Query(None),
    loader_id: Optional[int] = Query(None),
    truck_id: Optional[int] = Query(None),
    material_id: Optional[int] = Query(None),
    source: Optional[str] = Query(None, max_length=20),
    q: Optional[str] = Query(None, max_length=60),
    tab: Literal["all", "open", "review", "corrected", "void"] = Query("all"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return trip_service.list_trips(
        db, tenant, shift_id=shift_id, loader_id=loader_id, truck_id=truck_id, material_id=material_id,
        source=source, q=q, tab=tab, page=page, page_size=page_size,
    )


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/trips/export.xlsx")
def export_trips(
    shift_id: Optional[int] = Query(None),
    loader_id: Optional[int] = Query(None),
    material_id: Optional[int] = Query(None),
    source: Optional[str] = Query(None, max_length=20),
    q: Optional[str] = Query(None, max_length=60),
    tab: Literal["all", "open", "review", "corrected", "void"] = Query("all"),
    lang: Literal["mn", "en"] = Query("mn"),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    rows = trip_service.export_rows(
        db, tenant, tab=tab, shift_id=shift_id, loader_id=loader_id, material_id=material_id, source=source, q=q,
    )
    name = f"dispatch_trips_shift_{shift_id}.xlsx" if shift_id else "dispatch_trips.xlsx"
    return Response(
        content=export_service.trips_xlsx(db, tenant, rows, lang),
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.post("/trips", status_code=201)
def add_trip(
    data: TripCreate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatcher),
):
    now = utc_now()
    trip = trip_service.add_trip(
        db, tenant, truck_id=data.truck_equipment_id, loader_id=data.loader_equipment_id,
        loaded_at=data.loaded_at or now, source="dispatcher_radio", user=current_user, now=now,
        material_id=data.material_id, load_point_id=data.load_point_id, dump_point_id=data.dump_point_id,
        route_id=data.route_id, driver_name=data.driver_name, note=data.note,
    )
    db.commit()
    _after_write(db, tenant)
    return _trip_response(db, tenant, trip)


@router.get("/trips/{trip_id}")
def read_trip(
    trip_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return _trip_response(db, tenant, trip_service.get_trip(db, tenant, trip_id))


@router.post("/trips/{trip_id}/dump")
def close_trip(
    trip_id: int,
    data: TripDump,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatcher),
):
    trip = trip_service.close_trip(db, tenant, trip_id, utc_now(), data.dumped_at, data.confirm)
    db.commit()
    _after_write(db, tenant)
    return _trip_response(db, tenant, trip)


@router.post("/trips/{trip_id}/correct")
def correct_trip(
    trip_id: int,
    data: TripCorrection,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatcher),
):
    trip = trip_service.correct_trip(db, tenant, trip_id, data, current_user)
    db.commit()
    _after_write(db, tenant)
    _audit(db, current_user, "VOID_DISPATCH_TRIP" if data.void else "CORRECT_DISPATCH_TRIP", "DISPATCH_TRIP",
           trip.id, f"Trip {trip.seq}", data.reason)
    return _trip_response(db, tenant, trip)


@router.post("/trips/{trip_id}/mark-reviewed")
def mark_reviewed(
    trip_id: int,
    data: ReviewRequest,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatcher),
):
    trip = trip_service.mark_reviewed(db, tenant, trip_id, current_user, data.note)
    db.commit()
    _after_write(db, tenant)
    return _trip_response(db, tenant, trip)


@router.get("/trips/{trip_id}/history")
def read_trip_history(
    trip_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return trip_service.history(db, tenant, trip_id)


# ------------------------------------------------------------
# Delays
# ------------------------------------------------------------

def _delay_response(db: Session, tenant: dict, row) -> dict:
    names = {e.id: e.code for e in db.query(Equipment).filter_by(**scope(tenant)).all()}
    reasons = {r.id: r for r in db.query(DispatchDelayReason).filter_by(**scope(tenant)).all()}
    return delay_service.serialize(row, names, reasons)


@router.get("/delays")
def read_delays(
    shift_id: Optional[int] = Query(None),
    equipment_id: Optional[int] = Query(None),
    open_only: bool = Query(False),
    include_void: bool = Query(False),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return delay_service.list_delays(
        db, tenant, shift_id=shift_id, equipment_id=equipment_id, open_only=open_only, include_void=include_void,
        now=utc_now(),
    )


@router.get("/delays/export.xlsx")
def export_delays(
    shift_id: int = Query(...),
    lang: Literal["mn", "en"] = Query("mn"),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    shift = shift_service.get_shift(db, tenant, shift_id)
    rows = (
        db.query(DispatchDelay)
        .filter_by(**scope(tenant), shift_id=shift.id)
        .filter(DispatchDelay.status != "void")
        .order_by(DispatchDelay.started_at, DispatchDelay.id)
        .all()
    )
    return Response(
        content=export_service.delays_xlsx(db, tenant, rows, shift, utc_now(), lang),
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="dispatch_delays_shift_{shift.id}.xlsx"'},
    )


@router.post("/delays", status_code=201)
def add_delay(
    data: DelayCreate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_recorder),
):
    rows = delay_service.start_delay(
        db, tenant, equipment_ids=data.equipment_ids, reason_id=data.reason_id,
        started_at=data.started_at or utc_now(), ended_at=data.ended_at, note=data.note,
        source="dispatcher_radio", user=current_user,
    )
    db.commit()
    _after_write(db, tenant)
    return [_delay_response(db, tenant, r) for r in rows]


@router.post("/delays/{delay_id}/end")
def end_delay(
    delay_id: int,
    data: DelayEnd,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_recorder),
):
    row = delay_service.end_delay(db, tenant, delay_id, data.ended_at or utc_now())
    db.commit()
    _after_write(db, tenant)
    return _delay_response(db, tenant, row)


@router.post("/delays/{delay_id}/correct")
def correct_delay(
    delay_id: int,
    data: DelayCorrection,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatcher),
):
    row = delay_service.correct_delay(db, tenant, delay_id, data, current_user)
    db.commit()
    _after_write(db, tenant)
    _audit(db, current_user, "VOID_DISPATCH_DELAY" if data.void else "CORRECT_DISPATCH_DELAY", "DISPATCH_DELAY",
           row.id, f"Delay {row.id}", data.reason)
    return _delay_response(db, tenant, row)


@router.get("/delays/{delay_id}/history")
def read_delay_history(
    delay_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return delay_service.history(db, tenant, delay_id)


@router.post("/delays/{delay_id}/notify-maintenance")
def notify_maintenance(
    delay_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatcher),
):
    row = delay_service.notify_maintenance(db, tenant, delay_id, utc_now())
    db.commit()
    return _delay_response(db, tenant, row)


@router.post("/delays/{delay_id}/maintenance-ack")
def maintenance_ack(
    delay_id: int,
    data: MaintenanceAck,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatcher),
):
    row = delay_service.maintenance_ack(db, tenant, delay_id, data.by_name, data.expected_ready_at, utc_now())
    db.commit()
    _after_write(db, tenant)
    return _delay_response(db, tenant, row)


@router.get("/shifts/{shift_id}/time-model")
def read_time_model(
    shift_id: int,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    shift = shift_service.get_shift(db, tenant, shift_id)
    return delay_service.time_model(db, tenant, shift, utc_now())


# ------------------------------------------------------------
# Phone (checker): context and sync. Screens arrive in D6.
# ------------------------------------------------------------

@router.get("/phone/context")
def read_phone_context(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_recorder),
):
    return phone_service.context(db, tenant, current_user, utc_now())


@router.post("/sync")
def sync(
    data: SyncRequest,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_recorder),
):
    result = sync_service.process(db, tenant, data, current_user, utc_now())
    _after_write(db, tenant)
    return result


@router.get("/phone/conflicts")
def read_conflicts(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_dispatch_recorder),
):
    return sync_service.open_conflicts(db, tenant, current_user)
