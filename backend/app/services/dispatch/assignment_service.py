"""
Truck assignments during a shift, effective-dated.

Rows are never updated in place: a move closes the current row and
inserts a new one. The impact preview changes nothing.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.dispatch import DispatchLoadFactor, DispatchMaterial
from app.models.dispatch_records import DispatchAssignment, DispatchPlanLoader, DispatchShift, DispatchTrip
from app.models.equipment import Equipment
from app.services.dispatch import cycle_reference, plan_service, rules
from app.services.dispatch.common import as_utc, error, iso, scope, user_name


def at_time(db: Session, tenant: dict, shift_id: int, truck_id: int, moment: datetime) -> Optional[DispatchAssignment]:
    """The assignment in force for a truck at a moment."""

    moment = as_utc(moment)
    return (
        db.query(DispatchAssignment)
        .filter_by(**scope(tenant), shift_id=shift_id, truck_equipment_id=truck_id)
        .filter(
            DispatchAssignment.valid_from <= moment,
            or_(DispatchAssignment.valid_to.is_(None), DispatchAssignment.valid_to > moment),
        )
        .order_by(DispatchAssignment.valid_from.desc(), DispatchAssignment.id.desc())
        .first()
    )


def current(db: Session, tenant: dict, shift_id: int) -> list[DispatchAssignment]:
    return (
        db.query(DispatchAssignment)
        .filter_by(**scope(tenant), shift_id=shift_id)
        .filter(DispatchAssignment.valid_to.is_(None))
        .order_by(DispatchAssignment.truck_equipment_id)
        .all()
    )


def history(db: Session, tenant: dict, shift_id: int) -> list[DispatchAssignment]:
    return (
        db.query(DispatchAssignment)
        .filter_by(**scope(tenant), shift_id=shift_id)
        .order_by(DispatchAssignment.truck_equipment_id, DispatchAssignment.valid_from, DispatchAssignment.id)
        .all()
    )


def has_any(db: Session, tenant: dict, shift_id: int) -> bool:
    return db.query(DispatchAssignment.id).filter_by(**scope(tenant), shift_id=shift_id).first() is not None


def _unit(db: Session, tenant: dict, equipment_id: int, role: str, what: str) -> Equipment:
    row = db.query(Equipment).filter_by(**scope(tenant), id=equipment_id).first()
    if row is None or not row.is_active:
        raise error("equipment_not_found", f"{what} not found or not in use")
    if row.dispatch_role != role:
        raise error("equipment_role", f"{row.code} does not have the Dispatch role '{role}'")
    return row


def move(
    db: Session,
    tenant: dict,
    shift: DispatchShift,
    truck_id: int,
    loader_id: Optional[int],
    user,
    now: datetime,
    reason: Optional[str] = None,
    source: str = "dispatcher",
) -> DispatchAssignment:
    """Move a truck: close its current row and open a new one."""

    _unit(db, tenant, truck_id, "haul", "Truck")
    if loader_id is not None:
        _unit(db, tenant, loader_id, "load", "Loading unit")

    now = as_utc(now)
    existing = (
        db.query(DispatchAssignment)
        .filter_by(**scope(tenant), shift_id=shift.id, truck_equipment_id=truck_id)
        .filter(DispatchAssignment.valid_to.is_(None))
        .first()
    )
    if existing is not None and existing.loader_equipment_id == loader_id:
        raise error("already_there", "The truck is already assigned there")
    if existing is not None:
        existing.valid_to = now

    line = plan_service.line_for(db, tenant, shift.id, loader_id) if loader_id is not None else None
    row = DispatchAssignment(
        **scope(tenant), shift_id=shift.id, truck_equipment_id=truck_id, loader_equipment_id=loader_id,
        route_id=line.route_id if line else None,
        material_id=line.material_id if line else None,
        dump_point_id=line.dump_point_id if line else None,
        valid_from=now, source=source, reason=reason,
        created_by_user_id=getattr(user, "id", None), created_by_name=user_name(user),
    )
    db.add(row)
    db.flush()
    return row


def serialize(row: DispatchAssignment) -> dict:
    return {
        "id": row.id,
        "shift_id": row.shift_id,
        "truck_equipment_id": row.truck_equipment_id,
        "loader_equipment_id": row.loader_equipment_id,
        "route_id": row.route_id,
        "material_id": row.material_id,
        "dump_point_id": row.dump_point_id,
        "valid_from": iso(row.valid_from),
        "valid_to": iso(row.valid_to),
        "source": row.source,
        "reason": row.reason,
        "created_by_name": row.created_by_name,
    }


# ------------------------------------------------------------
# Impact preview (read-only)
# ------------------------------------------------------------

def _loader_stats(db: Session, tenant: dict, shift: DispatchShift) -> dict[int, dict]:
    """Per loading unit: load time, cycle without queue, tonnes per trip, kind, trips so far."""

    plan = plan_service.published_plan(db, tenant, shift.id)
    if plan is None:
        return {}

    lines = db.query(DispatchPlanLoader).filter_by(**scope(tenant), plan_id=plan.id).all()
    materials = {m.id: m for m in db.query(DispatchMaterial).filter_by(**scope(tenant)).all()}
    trips = (
        db.query(DispatchTrip)
        .filter_by(**scope(tenant), shift_id=shift.id)
        .filter(DispatchTrip.status != "void")
        .all()
    )
    refs = cycle_reference.References(db, tenant, shift)  # T8: last 14 shifts
    stats = {}
    for line in lines:
        mine = [t for t in trips if t.loader_equipment_id == line.loader_equipment_id]
        tonnes = [float(t.nominal_t) for t in mine if t.nominal_t is not None]
        factor_t = tonnes[-1] if tonnes else None
        if factor_t is None and line.material_id is not None:
            row = (
                db.query(DispatchLoadFactor)
                .filter_by(**scope(tenant), material_id=line.material_id, is_void=False)
                .order_by(DispatchLoadFactor.valid_from.desc())
                .first()
            )
            factor_t = float(row.tonnes) if row else None
        stats[line.loader_equipment_id] = {
            "load_time": 60.0 / float(line.planned_loads_per_hour) if line.planned_loads_per_hour else None,
            "cycle": refs.cycle(line.route_id),
            # history | shift | route_min. With the route's set minimum, the
            # fastest likely cycle, the change is an upper bound.
            "cycle_source": refs.source(line.route_id),
            "cycle_measured": refs.measured(line.route_id),
            "tonnes_per_trip": factor_t,
            "kind": materials[line.material_id].kind if line.material_id in materials else None,
            "done_t": sum(tonnes),
        }
    return stats


def _rate_per_hour(stat: dict, trucks: int) -> Optional[float]:
    """Loads per hour: limited by the trucks and by the excavator."""

    if trucks == 0:
        return 0.0
    if stat["cycle"] is None or stat["cycle"] <= 0:
        return None
    by_trucks = trucks * 60.0 / stat["cycle"]
    if stat["load_time"]:
        return min(by_trucks, 60.0 / stat["load_time"])
    return by_trucks


def preview(db: Session, tenant: dict, shift: DispatchShift, truck_id: int, to_loader_id: int, now: datetime) -> dict:
    """What moving a truck would do. Changes nothing; every number is a forecast."""

    _unit(db, tenant, truck_id, "haul", "Truck")
    _unit(db, tenant, to_loader_id, "load", "Loading unit")

    assigned = current(db, tenant, shift.id)
    counts: dict[int, int] = {}
    from_loader_id = None
    for row in assigned:
        if row.loader_equipment_id is None:
            continue
        counts[row.loader_equipment_id] = counts.get(row.loader_equipment_id, 0) + 1
        if row.truck_equipment_id == truck_id:
            from_loader_id = row.loader_equipment_id

    after = dict(counts)
    if from_loader_id is not None:
        after[from_loader_id] -= 1
    after[to_loader_id] = after.get(to_loader_id, 0) + 1

    stats = _loader_stats(db, tenant, shift)
    remaining_h = max((as_utc(shift.ends_at) - as_utc(now)).total_seconds() / 3600.0, 0.0)

    def forecast(trucks_by_loader: dict[int, int]) -> dict:
        total = 0.0
        ore = 0.0
        for loader_id, stat in stats.items():
            rate = _rate_per_hour(stat, trucks_by_loader.get(loader_id, 0))
            if rate is None or stat["tonnes_per_trip"] is None:
                return {"total_t": None, "ore_t": None}
            tonnes = stat["done_t"] + rate * remaining_h * stat["tonnes_per_trip"]
            total += tonnes
            if stat["kind"] == "ore":
                ore += tonnes
        return {"total_t": round(total), "ore_t": round(ore)}

    def match(loader_id: Optional[int], trucks_by_loader: dict[int, int]) -> Optional[float]:
        if loader_id is None or loader_id not in stats:
            return None
        value = rules.match_factor(
            trucks_by_loader.get(loader_id, 0), stats[loader_id]["load_time"], stats[loader_id]["cycle"]
        )
        return round(value, 2) if value is not None else None

    def effect(loader_id: Optional[int]) -> Optional[dict]:
        """One excavator's part of the change, so the panel can say why.

        A truck adds tonnes only where the excavator has spare loading
        capacity: at an excavator already loading at its limit the extra
        truck queues and adds nothing, and the truck's whole output is lost.
        """
        if loader_id is None or loader_id not in stats:
            return None
        stat = stats[loader_id]
        rate_before = _rate_per_hour(stat, counts.get(loader_id, 0))
        rate_after = _rate_per_hour(stat, after.get(loader_id, 0))
        limit = 60.0 / stat["load_time"] if stat["load_time"] else None
        change = None
        if rate_before is not None and rate_after is not None and stat["tonnes_per_trip"] is not None:
            change = round((rate_after - rate_before) * remaining_h * stat["tonnes_per_trip"])
        return {
            "loader_id": loader_id,
            "kind": stat["kind"],
            "change_t": change,
            "loads_per_hour_before": round(rate_before, 1) if rate_before is not None else None,
            "loads_per_hour_after": round(rate_after, 1) if rate_after is not None else None,
            "loading_limit_per_hour": round(limit, 1) if limit is not None else None,
            "at_limit_before": limit is not None and rate_before is not None and rate_before >= limit - 1e-9,
            "cycle_min": stat["cycle"],
            "cycle_source": stat["cycle_source"],
            "cycle_measured": stat["cycle_measured"],
        }

    effects = [e for e in (effect(from_loader_id), effect(to_loader_id)) if e is not None]
    # Only the two excavators change, so the total is the sum of their parts:
    # the panel's lines always add up (no separate rounding of a total).
    parts = [e["change_t"] for e in effects]
    change_total = sum(parts) if parts and all(p is not None for p in parts) else None
    change_ore = sum(e["change_t"] for e in effects if e["kind"] == "ore") if change_total is not None else None

    return {
        "truck_equipment_id": truck_id,
        "from_loader_id": from_loader_id,
        "to_loader_id": to_loader_id,
        "effects": effects,
        "change_total_t": change_total,
        "change_ore_t": change_ore,
        "from_match_before": match(from_loader_id, counts),
        "from_match_after": match(from_loader_id, after),
        "to_match_before": match(to_loader_id, counts),
        "to_match_after": match(to_loader_id, after),
        "forecast_before": forecast(counts),
        "forecast_after": forecast(after),
        "remaining_hours": round(remaining_h, 2),
        "is_forecast": True,
    }
