"""
What the checker phone needs to work offline (tech plan 5.1):
the current shift, this checker's loading unit, its trucks, materials,
delay reasons and settings. The screens themselves are phase D6.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.auth.dependencies import ROLE_LOAD_CHECKER, normalize_role
from app.models.dispatch import DispatchDelayReason, DispatchMaterial, DispatchPoint
from app.models.dispatch_records import DispatchPlanLoader, DispatchTrip
from app.models.equipment import Equipment
from app.services.dispatch import assignment_service, delay_service, plan_service, setup_service, shift_service
from app.services.dispatch.common import iso, local_date, num, scope
from app.services.dispatch.defaults import ensure_settings


def context(db: Session, tenant: dict, user, now: datetime) -> dict:
    settings = ensure_settings(db, tenant)
    base = {
        "server_now": iso(now),
        "settings": {
            "checker_undo_minutes": settings.checker_undo_minutes,
            "min_load_interval_min": num(settings.min_load_interval_min),
            "timezone": settings.timezone,
        },
    }
    try:
        shift = shift_service.shift_at(db, tenant, now)
    except HTTPException:
        return {**base, "shift": None, "missing": "no_shift", "loaders": []}

    shift_service.refresh_status(shift, now)
    db.commit()
    plan = plan_service.published_plan(db, tenant, shift.id)
    if plan is None:
        return {**base, "shift": shift_service.serialize(db, tenant, shift), "missing": "no_plan", "loaders": []}

    lines = db.query(DispatchPlanLoader).filter_by(**scope(tenant), plan_id=plan.id).all()
    is_checker = normalize_role(getattr(user, "role", None)) == ROLE_LOAD_CHECKER
    if is_checker:
        lines = [line for line in lines if line.checker_user_id == getattr(user, "id", None)]

    equipment = {e.id: e for e in db.query(Equipment).filter_by(**scope(tenant)).all()}
    points = {p.id: p for p in db.query(DispatchPoint).filter_by(**scope(tenant)).all()}
    materials = db.query(DispatchMaterial).filter_by(**scope(tenant), is_active=True).all()
    assigned = assignment_service.current(db, tenant, shift.id)
    trips = (
        db.query(DispatchTrip)
        .filter_by(**scope(tenant), shift_id=shift.id)
        .filter(DispatchTrip.status != "void")
        .all()
    )
    day = local_date(shift.starts_at, shift_service.zone_for(db, tenant))

    loaders = []
    for line in lines:
        trucks = []
        for row in assigned:
            if row.loader_equipment_id != line.loader_equipment_id:
                continue
            unit = equipment[row.truck_equipment_id]
            mine = [t for t in trips if t.truck_equipment_id == unit.id and t.loader_equipment_id == line.loader_equipment_id]
            trucks.append({
                "truck_equipment_id": unit.id,
                "code": unit.code,
                "assignment_id": row.id,
                "loads": len(mine),
                "last_load_at": iso(max((t.loaded_at for t in mine), default=None)),
            })
        models = {equipment[t["truck_equipment_id"]].model for t in trucks if equipment[t["truck_equipment_id"]].model}
        factors = []
        for material in materials:
            for model in models:
                factor = setup_service.factor_for(db, tenant, material.id, model, day)
                factors.append({
                    "material_id": material.id, "truck_model": model,
                    "tonnes": num(factor.tonnes) if factor else None,
                })
        loaders.append({
            "loader_equipment_id": line.loader_equipment_id,
            "code": equipment[line.loader_equipment_id].code,
            "material_id": line.material_id,
            "load_point": points[line.load_point_id].name if line.load_point_id in points else None,
            "dump_point": points[line.dump_point_id].name if line.dump_point_id in points else None,
            "planned_trips": line.planned_trips,
            "trucks": trucks,
            "factors": factors,
        })

    reasons = (
        db.query(DispatchDelayReason)
        .filter_by(**scope(tenant), is_active=True, is_computed=False)
        .order_by(DispatchDelayReason.sort)
        .all()
    )
    allowed = [r for r in reasons if delay_service._may_record(r, user)]
    return {
        **base,
        "shift": shift_service.serialize(db, tenant, shift),
        "missing": None if loaders else "not_assigned",
        "loaders": loaders,
        "materials": [{"id": m.id, "code": m.code, "name": m.name, "kind": m.kind} for m in materials],
        "reasons": [
            {"id": r.id, "code": r.code, "name": r.name, "category": r.category,
             "note_required": r.note_required, "notify_maintenance": r.notify_maintenance}
            for r in allowed
        ],
    }
