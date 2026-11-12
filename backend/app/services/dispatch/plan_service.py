"""
Shift plans (board 03): draft, check, publish, reopen, copy.

A plan is versioned. Publishing makes it the plan the shift runs on
and creates the truck assignments; reopening starts a new draft while
the published version stays readable.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from fastapi import status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.dispatch import DispatchDelayReason, DispatchMaterial, DispatchPoint, DispatchRoute
from app.models.dispatch_records import (
    DispatchAssignment,
    DispatchDelay,
    DispatchPlanItem,
    DispatchPlanLoader,
    DispatchPlanTruck,
    DispatchShift,
    DispatchShiftPlan,
)
from app.models.equipment import Equipment
from app.schemas.dispatch_records import PlanUpdate
from app.services.dispatch import cycle_reference, rules, setup_service, shift_service
from app.services.dispatch.common import as_utc, error, iso, local_date, num, scope, user_name


def get_plan(db: Session, tenant: dict, plan_id: int) -> DispatchShiftPlan:
    row = db.query(DispatchShiftPlan).filter_by(**scope(tenant), id=plan_id).first()
    if row is None:
        raise error("not_found", "Plan not found", status.HTTP_404_NOT_FOUND)
    return row


def latest_plan(db: Session, tenant: dict, shift_id: int) -> Optional[DispatchShiftPlan]:
    return (
        db.query(DispatchShiftPlan)
        .filter_by(**scope(tenant), shift_id=shift_id)
        .order_by(DispatchShiftPlan.version.desc())
        .first()
    )


def published_plan(db: Session, tenant: dict, shift_id: int) -> Optional[DispatchShiftPlan]:
    return db.query(DispatchShiftPlan).filter_by(**scope(tenant), shift_id=shift_id, status="published").first()


def line_for(db: Session, tenant: dict, shift_id: int, loader_id: int) -> Optional[DispatchPlanLoader]:
    """The published plan's line for a loading unit."""

    plan = published_plan(db, tenant, shift_id)
    if plan is None:
        return None
    return db.query(DispatchPlanLoader).filter_by(**scope(tenant), plan_id=plan.id, loader_equipment_id=loader_id).first()


def _next_version(db: Session, tenant: dict, shift_id: int) -> int:
    current = db.query(func.max(DispatchShiftPlan.version)).filter_by(**scope(tenant), shift_id=shift_id).scalar()
    return (current or 0) + 1


def _copy_lines(db: Session, tenant: dict, source: DispatchShiftPlan, target: DispatchShiftPlan, shift: DispatchShift) -> None:
    source_shift = shift_service.get_shift(db, tenant, source.shift_id)
    # Planned delays keep their time of day when copied to another shift.
    offset = as_utc(shift.starts_at) - as_utc(source_shift.starts_at)

    for line in db.query(DispatchPlanLoader).filter_by(**scope(tenant), plan_id=source.id).all():
        copy = DispatchPlanLoader(
            **scope(tenant), plan_id=target.id, loader_equipment_id=line.loader_equipment_id,
            operator_name=line.operator_name, operator_user_id=line.operator_user_id,
            checker_user_id=line.checker_user_id, checker_name=line.checker_name,
            load_point_id=line.load_point_id, material_id=line.material_id,
            dump_point_id=line.dump_point_id, route_id=line.route_id,
            planned_trips=line.planned_trips, planned_loads_per_hour=line.planned_loads_per_hour,
            note=line.note,
        )
        db.add(copy)
        db.flush()
        for truck in db.query(DispatchPlanTruck).filter_by(**scope(tenant), plan_loader_id=line.id).all():
            db.add(DispatchPlanTruck(
                **scope(tenant), plan_loader_id=copy.id, truck_equipment_id=truck.truck_equipment_id,
                driver_name=truck.driver_name, driver_user_id=truck.driver_user_id,
                uncertain=truck.uncertain, uncertain_note=truck.uncertain_note,
            ))
    for item in db.query(DispatchPlanItem).filter_by(**scope(tenant), plan_id=source.id).all():
        db.add(DispatchPlanItem(
            **scope(tenant), plan_id=target.id, kind=item.kind, reason_id=item.reason_id,
            starts_at=as_utc(item.starts_at) + offset if item.starts_at else None,
            ends_at=as_utc(item.ends_at) + offset if item.ends_at else None,
            scope=item.scope, equipment_ids=item.equipment_ids, text=item.text,
        ))
    db.flush()


def create_draft(
    db: Session,
    tenant: dict,
    shift_id: int,
    now: datetime,
    copy_from_shift_id: Optional[int] = None,
) -> DispatchShiftPlan:
    """A new draft for a shift, optionally copied from another shift's plan."""

    shift = shift_service.get_shift(db, tenant, shift_id)
    latest = latest_plan(db, tenant, shift_id)
    if latest is not None and latest.status == "draft":
        raise error("draft_exists", "This shift already has a draft plan", status.HTTP_409_CONFLICT)
    if latest is not None and latest.status == "published":
        raise error("plan_published", "This shift's plan is published; reopen it to change it", status.HTTP_409_CONFLICT)

    source = None
    if copy_from_shift_id is not None:
        source = published_plan(db, tenant, copy_from_shift_id) or latest_plan(db, tenant, copy_from_shift_id)
        if source is None:
            raise error("no_plan_to_copy", "That shift has no plan to copy")

    plan = DispatchShiftPlan(
        **scope(tenant), shift_id=shift.id, version=_next_version(db, tenant, shift.id), status="draft",
        copied_from_plan_id=source.id if source else None, saved_at=now,
    )
    db.add(plan)
    db.flush()
    if source is not None:
        _copy_lines(db, tenant, source, plan, shift)
    return plan


def _equipment(db: Session, tenant: dict, equipment_id: int, role: str, what: str) -> Equipment:
    row = db.query(Equipment).filter_by(**scope(tenant), id=equipment_id).first()
    if row is None or not row.is_active:
        raise error("equipment_not_found", f"{what} not found or not in use")
    if row.dispatch_role != role:
        raise error("equipment_role", f"{row.code} does not have the Dispatch role '{role}'")
    return row


def _exists(db: Session, model, tenant: dict, row_id: Optional[int], code: str, what: str) -> None:
    if row_id is not None and db.query(model.id).filter_by(**scope(tenant), id=row_id).first() is None:
        raise error(code, f"{what} not found")


def save_draft(db: Session, tenant: dict, plan_id: int, data: PlanUpdate, now: datetime) -> DispatchShiftPlan:
    """Replace a draft's lines with what the page sent."""

    plan = get_plan(db, tenant, plan_id)
    if plan.status != "draft":
        raise error("plan_not_draft", "Only a draft plan can be changed", status.HTTP_409_CONFLICT)

    seen_trucks: set[int] = set()
    seen_loaders: set[int] = set()
    for line in data.loaders:
        _equipment(db, tenant, line.loader_equipment_id, "load", "Loading unit")
        if line.loader_equipment_id in seen_loaders:
            raise error("loader_twice", "A loading unit can only appear once in a plan")
        seen_loaders.add(line.loader_equipment_id)
        _exists(db, DispatchPoint, tenant, line.load_point_id, "point_not_found", "Load point")
        _exists(db, DispatchPoint, tenant, line.dump_point_id, "point_not_found", "Dump point")
        _exists(db, DispatchMaterial, tenant, line.material_id, "material_not_found", "Material")
        _exists(db, DispatchRoute, tenant, line.route_id, "route_not_found", "Route")
        for truck in line.trucks:
            _equipment(db, tenant, truck.truck_equipment_id, "haul", "Truck")
            if truck.truck_equipment_id in seen_trucks:
                raise error("truck_already_assigned", "A truck can only be planned once per shift")
            seen_trucks.add(truck.truck_equipment_id)
    for item in data.items:
        _exists(db, DispatchDelayReason, tenant, item.reason_id, "reason_not_found", "Delay reason")

    lines = db.query(DispatchPlanLoader).filter_by(**scope(tenant), plan_id=plan.id).all()
    for line in lines:
        db.query(DispatchPlanTruck).filter_by(**scope(tenant), plan_loader_id=line.id).delete()
    db.query(DispatchPlanLoader).filter_by(**scope(tenant), plan_id=plan.id).delete()
    db.query(DispatchPlanItem).filter_by(**scope(tenant), plan_id=plan.id).delete()

    for line in data.loaders:
        values = line.model_dump(exclude={"trucks"})
        row = DispatchPlanLoader(**scope(tenant), plan_id=plan.id, **values)
        db.add(row)
        db.flush()
        for truck in line.trucks:
            db.add(DispatchPlanTruck(**scope(tenant), plan_loader_id=row.id, **truck.model_dump()))
    for item in data.items:
        db.add(DispatchPlanItem(**scope(tenant), plan_id=plan.id, **item.model_dump()))

    plan.note = data.note
    plan.saved_at = now
    db.flush()
    return plan


def _working_minutes(shift: DispatchShift, items: list[DispatchPlanItem]) -> float:
    total = (as_utc(shift.ends_at) - as_utc(shift.starts_at)).total_seconds() / 60.0
    planned = sum(
        (as_utc(i.ends_at) - as_utc(i.starts_at)).total_seconds() / 60.0
        for i in items
        if i.kind in ("planned_delay", "blast") and i.scope == "all" and i.starts_at and i.ends_at
    )
    return max(total - planned, 0.0)


def working_hours(shift: DispatchShift, items: list[DispatchPlanItem]) -> float:
    """The plan's working hours as check_plan() reports them, without the rest of the check."""

    return round(_working_minutes(shift, items) / 60.0, 2)


def check_plan(db: Session, tenant: dict, plan: DispatchShiftPlan, refs=None) -> dict:
    """Warnings shown before publishing, and the planned totals."""

    shift = shift_service.get_shift(db, tenant, plan.shift_id)
    zone = shift_service.zone_for(db, tenant)
    shift_day = local_date(shift.starts_at, zone)
    lines = db.query(DispatchPlanLoader).filter_by(**scope(tenant), plan_id=plan.id).all()
    items = db.query(DispatchPlanItem).filter_by(**scope(tenant), plan_id=plan.id).all()
    working_hours = _working_minutes(shift, items) / 60.0

    equipment = {e.id: e for e in db.query(Equipment).filter_by(**scope(tenant)).all()}
    points = {p.id: p for p in db.query(DispatchPoint).filter_by(**scope(tenant)).all()}
    refs = refs or cycle_reference.References(db, tenant, shift)
    warnings: list[dict] = []
    total_trips = 0
    total_tonnes: Optional[Decimal] = Decimal(0)
    planned_trucks: set[int] = set()
    uncertain_trucks = 0
    named_people = 0
    line_info: list[dict] = []
    by_material: dict[int, dict] = {}

    for line in lines:
        loader = equipment[line.loader_equipment_id]
        trucks = db.query(DispatchPlanTruck).filter_by(**scope(tenant), plan_loader_id=line.id).all()
        if not trucks:
            warnings.append({"code": "loader_without_trucks", "severity": "warning", "equipment": loader.code})
        if line.checker_user_id is None and not line.checker_name:
            warnings.append({"code": "loader_without_checker", "severity": "warning", "equipment": loader.code})
        if line.material_id is None or line.dump_point_id is None or line.load_point_id is None:
            warnings.append({"code": "line_incomplete", "severity": "warning", "equipment": loader.code})

        if line.operator_name or line.operator_user_id:
            named_people += 1
        for truck in trucks:
            unit = equipment[truck.truck_equipment_id]
            planned_trucks.add(unit.id)
            if truck.driver_name or truck.driver_user_id:
                named_people += 1
            if truck.uncertain:
                uncertain_trucks += 1
                warnings.append({"code": "truck_uncertain", "severity": "warning", "equipment": unit.code,
                                 "note": truck.uncertain_note})
            in_delay = (
                db.query(DispatchDelay.id)
                .filter_by(**scope(tenant), equipment_id=unit.id, category="technical", ended_at=None)
                .filter(DispatchDelay.status != "void")
                .first()
            )
            if in_delay is not None and not truck.uncertain:
                warnings.append({"code": "truck_in_repair", "severity": "warning", "equipment": unit.code})

        trips = line.planned_trips or 0
        total_trips += trips
        factor = None
        models = {equipment[t.truck_equipment_id].model for t in trucks if equipment[t.truck_equipment_id].model}
        if line.material_id is not None:
            for model in models:
                factor = setup_service.factor_for(db, tenant, line.material_id, model, shift_day)
                if factor is None:
                    warnings.append({"code": "no_load_factor", "severity": "warning", "equipment": loader.code,
                                     "truck_model": model})
        if trips and factor is None:
            total_tonnes = None
        elif total_tonnes is not None and factor is not None:
            line_tonnes = rules.nominal_tonnes(trips, factor.tonnes)
            total_tonnes += line_tonnes
            dump = points.get(line.dump_point_id)
            if dump is not None and dump.capacity_tph and working_hours:
                limit = float(dump.capacity_tph) * working_hours
                if float(line_tonnes) > limit:
                    warnings.append({"code": "over_dump_capacity", "severity": "warning", "equipment": loader.code,
                                     "limit_t": round(limit)})

        if line.planned_loads_per_hour and trips > float(line.planned_loads_per_hour) * working_hours:
            warnings.append({"code": "over_loader_capacity", "severity": "warning", "equipment": loader.code,
                             "limit_trips": int(float(line.planned_loads_per_hour) * working_hours)})

        # Planning estimate: trucks x load time / the route's reference cycle
        # (T8: median over the last 14 shifts, or the set minimum until then).
        reference = refs.cycle(line.route_id)
        load_time = 60.0 / float(line.planned_loads_per_hour) if line.planned_loads_per_hour else None
        match = rules.match_factor(len(trucks), load_time, reference)
        sure = [t for t in trucks if not t.uncertain]
        match_sure = rules.match_factor(len(sure), load_time, reference) if len(sure) != len(trucks) else None
        if not trips:
            line_tonnes = Decimal(0)
        else:
            line_tonnes = rules.nominal_tonnes(trips, factor.tonnes) if factor is not None else None
        line_info.append({
            "loader_equipment_id": line.loader_equipment_id,
            "trucks": len(trucks),
            "planned_trips": trips,
            "nominal_t": float(line_tonnes) if line_tonnes is not None else None,
            "factor_t": float(factor.tonnes) if factor is not None else None,
            "capacity_trips": int(float(line.planned_loads_per_hour) * working_hours) if line.planned_loads_per_hour else None,
            "match_factor": round(match, 2) if match is not None else None,
            "match_factor_without_uncertain": round(match_sure, 2) if match_sure is not None else None,
            "reference_cycle_min": reference,
            "reference_source": refs.source(line.route_id),
        })
        if line.material_id is not None:
            entry = by_material.setdefault(line.material_id, {"material_id": line.material_id, "trips": 0, "nominal_t": 0.0})
            entry["trips"] += trips
            if entry["nominal_t"] is not None:
                entry["nominal_t"] = entry["nominal_t"] + float(line_tonnes) if line_tonnes is not None else None

    unplanned = sorted(
        e.code for e in equipment.values()
        if e.dispatch_role == "haul" and e.is_active and e.id not in planned_trucks
    )
    if unplanned:
        warnings.append({"code": "trucks_not_planned", "severity": "info", "equipment": ", ".join(unplanned)})

    haul_active = sum(1 for e in equipment.values() if e.dispatch_role == "haul" and e.is_active)
    return {
        "warnings": warnings,
        "total_trips": total_trips,
        # None when a load factor is missing: never a partial sum.
        "total_nominal_t": float(total_tonnes) if total_tonnes is not None else None,
        "working_hours": round(working_hours, 2),
        "lines": line_info,
        "by_material": list(by_material.values()),
        "trucks_planned": len(planned_trucks),
        "trucks_active": haul_active,
        "trucks_uncertain": uncertain_trucks,
        "people_named": named_people,
        "people_needed": len(planned_trucks) + len(lines),
    }


def _create_assignments(db: Session, tenant: dict, plan: DispatchShiftPlan, shift: DispatchShift, user) -> int:
    created = 0
    lines = db.query(DispatchPlanLoader).filter_by(**scope(tenant), plan_id=plan.id).all()
    for line in lines:
        for truck in db.query(DispatchPlanTruck).filter_by(**scope(tenant), plan_loader_id=line.id).all():
            db.add(DispatchAssignment(
                **scope(tenant), shift_id=shift.id, truck_equipment_id=truck.truck_equipment_id,
                loader_equipment_id=line.loader_equipment_id, route_id=line.route_id,
                material_id=line.material_id, dump_point_id=line.dump_point_id,
                valid_from=shift.starts_at, source="plan",
                created_by_user_id=getattr(user, "id", None), created_by_name=user_name(user),
            ))
            created += 1
    db.flush()
    return created


def publish(db: Session, tenant: dict, plan_id: int, user, now: datetime) -> dict:
    """
    Publish a draft. Before the shift starts, the assignments follow
    the plan; once it has started, the dispatcher owns them and a
    republish leaves them alone.
    """

    plan = get_plan(db, tenant, plan_id)
    if plan.status != "draft":
        raise error("plan_not_draft", "Only a draft plan can be published", status.HTTP_409_CONFLICT)
    if db.query(DispatchPlanLoader.id).filter_by(**scope(tenant), plan_id=plan.id).first() is None:
        raise error("plan_empty", "Add at least one loading unit before publishing")

    shift = shift_service.get_shift(db, tenant, plan.shift_id)
    checks = check_plan(db, tenant, plan)

    previous = published_plan(db, tenant, shift.id)
    if previous is not None:
        previous.status = "superseded"
    plan.status = "published"
    plan.published_at = now
    plan.published_by_user_id = getattr(user, "id", None)
    plan.published_by_name = user_name(user)
    plan.checks = checks
    if shift.supervisor_user_id is None:
        shift.supervisor_user_id = getattr(user, "id", None)
        shift.supervisor_name = user_name(user)
    db.flush()

    existing = db.query(DispatchAssignment).filter_by(**scope(tenant), shift_id=shift.id).all()
    started = as_utc(now) >= as_utc(shift.starts_at)
    created = 0
    if not existing:
        created = _create_assignments(db, tenant, plan, shift, user)
    elif not started:
        # Not started yet: earlier rows end at their own start (zero
        # length, so never in force) and the new plan takes over.
        for row in existing:
            if row.valid_to is None:
                row.valid_to = row.valid_from
        db.flush()
        created = _create_assignments(db, tenant, plan, shift, user)
    return {"plan": plan, "checks": checks, "assignments_created": created}


def reopen(db: Session, tenant: dict, plan_id: int, now: datetime) -> DispatchShiftPlan:
    """Start a new draft from a published plan; the published one stays in force."""

    plan = get_plan(db, tenant, plan_id)
    if plan.status != "published":
        raise error("plan_not_published", "Only a published plan can be reopened", status.HTTP_409_CONFLICT)
    latest = latest_plan(db, tenant, plan.shift_id)
    if latest is not None and latest.status == "draft":
        raise error("draft_exists", "This shift already has a draft plan", status.HTTP_409_CONFLICT)
    shift = shift_service.get_shift(db, tenant, plan.shift_id)
    draft = DispatchShiftPlan(
        **scope(tenant), shift_id=shift.id, version=_next_version(db, tenant, shift.id), status="draft",
        copied_from_plan_id=plan.id, saved_at=now,
    )
    db.add(draft)
    db.flush()
    _copy_lines(db, tenant, plan, draft, shift)
    return draft


def serialize(db: Session, tenant: dict, plan: DispatchShiftPlan) -> dict:
    lines = []
    for line in db.query(DispatchPlanLoader).filter_by(**scope(tenant), plan_id=plan.id).order_by(DispatchPlanLoader.id).all():
        trucks = db.query(DispatchPlanTruck).filter_by(**scope(tenant), plan_loader_id=line.id).order_by(DispatchPlanTruck.id).all()
        lines.append({
            "id": line.id,
            "loader_equipment_id": line.loader_equipment_id,
            "operator_name": line.operator_name,
            "operator_user_id": line.operator_user_id,
            "checker_user_id": line.checker_user_id,
            "checker_name": line.checker_name,
            "load_point_id": line.load_point_id,
            "material_id": line.material_id,
            "dump_point_id": line.dump_point_id,
            "route_id": line.route_id,
            "planned_trips": line.planned_trips,
            "planned_loads_per_hour": num(line.planned_loads_per_hour),
            "note": line.note,
            "trucks": [
                {
                    "truck_equipment_id": t.truck_equipment_id,
                    "driver_name": t.driver_name,
                    "driver_user_id": t.driver_user_id,
                    "uncertain": t.uncertain,
                    "uncertain_note": t.uncertain_note,
                }
                for t in trucks
            ],
        })
    items = [
        {
            "id": i.id, "kind": i.kind, "reason_id": i.reason_id,
            "starts_at": iso(i.starts_at), "ends_at": iso(i.ends_at),
            "scope": i.scope, "equipment_ids": i.equipment_ids, "text": i.text,
        }
        for i in db.query(DispatchPlanItem).filter_by(**scope(tenant), plan_id=plan.id).order_by(DispatchPlanItem.id).all()
    ]
    return {
        "id": plan.id,
        "shift_id": plan.shift_id,
        "version": plan.version,
        "status": plan.status,
        "copied_from_plan_id": plan.copied_from_plan_id,
        "saved_at": iso(plan.saved_at),
        "published_at": iso(plan.published_at),
        "published_by_name": plan.published_by_name,
        "checks": plan.checks,
        "note": plan.note,
        "loaders": lines,
        "items": items,
    }
