"""
Mine Dispatch setup (board 08): settings and master data, per site.

Errors use the Fuel shape {"code", "message"} so the UI can translate
them. Rows are never deleted: master data is deactivated, a wrong
load factor is voided with a reason.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.dispatch import (
    DispatchAlertRule,
    DispatchCrew,
    DispatchDelayReason,
    DispatchLoadFactor,
    DispatchMaterial,
    DispatchPoint,
    DispatchRoute,
    DispatchSettings,
    DispatchShiftPattern,
)
from app.models.equipment import Equipment
from app.schemas.dispatch import (
    AlertRuleUpdate,
    CrewCreate,
    CrewUpdate,
    DelayReasonCreate,
    DelayReasonUpdate,
    LoadFactorCreate,
    MaterialCreate,
    MaterialUpdate,
    PointCreate,
    PointUpdate,
    RouteCreate,
    RouteUpdate,
    SettingsUpdate,
    ShiftPatternCreate,
    ShiftPatternUpdate,
)
from app.services.dispatch import rules
from app.services.dispatch.defaults import ALERT_RULES, ensure_settings
from app.services.module_license_service import is_module_enabled


# Channels with no provider in this release (decision T11).
UNAVAILABLE_CHANNELS = ("sms",)


def _error(code: str, message: str, status_code: int = 422) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def _scope(tenant: dict) -> dict:
    return {"company_id": tenant["company_id"], "mine_id": tenant["mine_id"]}


def _get(db: Session, model, tenant: dict, row_id: int, what: str):
    row = db.query(model).filter_by(**_scope(tenant), id=row_id).first()
    if row is None:
        raise _error("not_found", f"{what} not found", status.HTTP_404_NOT_FOUND)
    return row


def _code_taken(db: Session, model, tenant: dict, code: str) -> bool:
    return db.query(model.id).filter_by(**_scope(tenant), code=code).first() is not None


def _apply(row, changes: dict) -> None:
    for key, value in changes.items():
        setattr(row, key, value)


def _save(db: Session, row):
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


# ------------------------------------------------------------
# Settings
# ------------------------------------------------------------

def get_settings(db: Session, tenant: dict) -> DispatchSettings:
    return ensure_settings(db, tenant)


def update_settings(db: Session, tenant: dict, data: SettingsUpdate) -> DispatchSettings:
    row = ensure_settings(db, tenant)
    _apply(row, data.model_dump(exclude_unset=True))
    return _save(db, row)


# ------------------------------------------------------------
# Shift patterns and crews
# ------------------------------------------------------------

def serialize_pattern(row: DispatchShiftPattern) -> dict:
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "name_en": row.name_en,
        "start_time": row.start_time,
        "end_time": row.end_time,
        "crosses_midnight": rules.crosses_midnight(row.start_time, row.end_time),
        "minutes": rules.shift_minutes(row.start_time, row.end_time),
        "sort": row.sort,
        "is_active": row.is_active,
    }


def list_patterns(db: Session, tenant: dict) -> list[dict]:
    rows = (
        db.query(DispatchShiftPattern)
        .filter_by(**_scope(tenant))
        .order_by(DispatchShiftPattern.sort, DispatchShiftPattern.id)
        .all()
    )
    return [serialize_pattern(r) for r in rows]


def create_pattern(db: Session, tenant: dict, data: ShiftPatternCreate) -> dict:
    if _code_taken(db, DispatchShiftPattern, tenant, data.code):
        raise _error("code_taken", f"Shift '{data.code}' already exists", status.HTTP_409_CONFLICT)
    row = _save(db, DispatchShiftPattern(**_scope(tenant), is_active=True, **data.model_dump()))
    return serialize_pattern(row)


def update_pattern(db: Session, tenant: dict, pattern_id: int, data: ShiftPatternUpdate) -> dict:
    row = _get(db, DispatchShiftPattern, tenant, pattern_id, "Shift")
    changes = data.model_dump(exclude_unset=True)
    start = changes.get("start_time", row.start_time)
    end = changes.get("end_time", row.end_time)
    if start == end:
        raise _error("shift_zero_length", "A shift cannot start and end at the same time")
    _apply(row, changes)
    return serialize_pattern(_save(db, row))


def list_crews(db: Session, tenant: dict) -> list[DispatchCrew]:
    return db.query(DispatchCrew).filter_by(**_scope(tenant)).order_by(DispatchCrew.code).all()


def create_crew(db: Session, tenant: dict, data: CrewCreate) -> DispatchCrew:
    if _code_taken(db, DispatchCrew, tenant, data.code):
        raise _error("code_taken", f"Crew '{data.code}' already exists", status.HTTP_409_CONFLICT)
    return _save(db, DispatchCrew(**_scope(tenant), is_active=True, **data.model_dump()))


def update_crew(db: Session, tenant: dict, crew_id: int, data: CrewUpdate) -> DispatchCrew:
    row = _get(db, DispatchCrew, tenant, crew_id, "Crew")
    _apply(row, data.model_dump(exclude_unset=True))
    return _save(db, row)


# ------------------------------------------------------------
# Materials and load factors
# ------------------------------------------------------------

def list_materials(db: Session, tenant: dict) -> list[DispatchMaterial]:
    return db.query(DispatchMaterial).filter_by(**_scope(tenant)).order_by(DispatchMaterial.id).all()


def create_material(db: Session, tenant: dict, data: MaterialCreate) -> DispatchMaterial:
    if _code_taken(db, DispatchMaterial, tenant, data.code):
        raise _error("code_taken", f"Material '{data.code}' already exists", status.HTTP_409_CONFLICT)
    return _save(db, DispatchMaterial(**_scope(tenant), is_active=True, **data.model_dump()))


def update_material(db: Session, tenant: dict, material_id: int, data: MaterialUpdate) -> DispatchMaterial:
    row = _get(db, DispatchMaterial, tenant, material_id, "Material")
    _apply(row, data.model_dump(exclude_unset=True))
    return _save(db, row)


def list_load_factors(
    db: Session,
    tenant: dict,
    *,
    material_id: Optional[int] = None,
    truck_model: Optional[str] = None,
    include_void: bool = True,
) -> list[DispatchLoadFactor]:
    query = db.query(DispatchLoadFactor).filter_by(**_scope(tenant))
    if material_id is not None:
        query = query.filter(DispatchLoadFactor.material_id == material_id)
    if truck_model:
        query = query.filter(DispatchLoadFactor.truck_model == truck_model.strip())
    if not include_void:
        query = query.filter(DispatchLoadFactor.is_void.is_(False))
    return query.order_by(
        DispatchLoadFactor.material_id,
        DispatchLoadFactor.truck_model,
        DispatchLoadFactor.valid_from.desc(),
        DispatchLoadFactor.id.desc(),
    ).all()


def _lowest_payload(db: Session, tenant: dict, truck_model: str) -> Optional[Decimal]:
    return (
        db.query(func.min(Equipment.nominal_payload_t))
        .filter(
            Equipment.company_id == tenant["company_id"],
            Equipment.mine_id == tenant["mine_id"],
            Equipment.model == truck_model,
            Equipment.is_active.is_(True),
            Equipment.nominal_payload_t.isnot(None),
        )
        .scalar()
    )


def create_load_factor(db: Session, tenant: dict, data: LoadFactorCreate, user) -> DispatchLoadFactor:
    _get(db, DispatchMaterial, tenant, data.material_id, "Material")

    payload = _lowest_payload(db, tenant, data.truck_model)
    if not rules.factor_fits_payload(Decimal(str(data.tonnes)), payload):
        raise _error(
            "factor_above_payload",
            f"{data.tonnes} t is above the {data.truck_model} rated payload of {float(payload):g} t",
        )

    duplicate = (
        db.query(DispatchLoadFactor.id)
        .filter_by(
            **_scope(tenant),
            material_id=data.material_id,
            truck_model=data.truck_model,
            valid_from=data.valid_from,
            is_void=False,
        )
        .first()
    )
    if duplicate is not None:
        raise _error(
            "factor_exists",
            "A factor for this material, truck model and date already exists; void it first",
            status.HTTP_409_CONFLICT,
        )

    return _save(db, DispatchLoadFactor(
        **_scope(tenant),
        material_id=data.material_id,
        truck_model=data.truck_model,
        tonnes=data.tonnes,
        valid_from=data.valid_from,
        source=data.source,
        sample_trips=data.sample_trips,
        created_by_user_id=getattr(user, "id", None),
        created_by_name=_user_name(user),
        is_void=False,
    ))


def void_load_factor(db: Session, tenant: dict, factor_id: int, reason: str, user, now: datetime) -> DispatchLoadFactor:
    row = _get(db, DispatchLoadFactor, tenant, factor_id, "Load factor")
    if row.is_void:
        raise _error("already_void", "This load factor is already void", status.HTTP_409_CONFLICT)
    row.is_void = True
    row.void_reason = reason
    row.voided_by_name = _user_name(user)
    row.voided_at = now
    return _save(db, row)


def factor_for(
    db: Session,
    tenant: dict,
    material_id: int,
    truck_model: str,
    on_date: date,
) -> Optional[DispatchLoadFactor]:
    """The load factor in force on a date (tech plan 2.1), or None."""

    rows = list_load_factors(db, tenant, material_id=material_id, truck_model=truck_model, include_void=False)
    picked = rules.pick_load_factor(
        (rules.FactorRow(id=r.id, tonnes=r.tonnes, valid_from=r.valid_from, is_void=r.is_void) for r in rows),
        on_date,
    )
    if picked is None:
        return None
    return next(r for r in rows if r.id == picked.id)


# ------------------------------------------------------------
# Points and routes
# ------------------------------------------------------------

def _check_materials(db: Session, tenant: dict, material_ids: Optional[list[int]]) -> Optional[list[int]]:
    if material_ids is None:
        return None
    ids = list(dict.fromkeys(material_ids))
    found = {
        r.id for r in db.query(DispatchMaterial.id)
        .filter_by(**_scope(tenant))
        .filter(DispatchMaterial.id.in_(ids))
    }
    missing = [i for i in ids if i not in found]
    if missing:
        raise _error("material_not_found", f"Unknown material ids: {missing}")
    return ids


def list_points(db: Session, tenant: dict, kind: Optional[str] = None) -> list[DispatchPoint]:
    query = db.query(DispatchPoint).filter_by(**_scope(tenant))
    if kind:
        query = query.filter(DispatchPoint.kind == kind)
    return query.order_by(DispatchPoint.kind, DispatchPoint.code).all()


def create_point(db: Session, tenant: dict, data: PointCreate) -> DispatchPoint:
    if _code_taken(db, DispatchPoint, tenant, data.code):
        raise _error("code_taken", f"Point '{data.code}' already exists", status.HTTP_409_CONFLICT)
    values = data.model_dump()
    values["allowed_material_ids"] = _check_materials(db, tenant, data.allowed_material_ids)
    return _save(db, DispatchPoint(**_scope(tenant), **values))


def update_point(db: Session, tenant: dict, point_id: int, data: PointUpdate) -> DispatchPoint:
    row = _get(db, DispatchPoint, tenant, point_id, "Point")
    changes = data.model_dump(exclude_unset=True)
    if "allowed_material_ids" in changes:
        changes["allowed_material_ids"] = _check_materials(db, tenant, changes["allowed_material_ids"])
    _apply(row, changes)
    return _save(db, row)


def list_routes(db: Session, tenant: dict) -> list[DispatchRoute]:
    return db.query(DispatchRoute).filter_by(**_scope(tenant)).order_by(DispatchRoute.code, DispatchRoute.id).all()


def create_route(db: Session, tenant: dict, data: RouteCreate) -> DispatchRoute:
    start = _get(db, DispatchPoint, tenant, data.from_point_id, "Start point")
    end = _get(db, DispatchPoint, tenant, data.to_point_id, "End point")
    if start.kind != "load" or end.kind != "dump":
        raise _error("route_points", "A route runs from a load point to a dump point")

    exists = (
        db.query(DispatchRoute.id)
        .filter_by(**_scope(tenant), from_point_id=start.id, to_point_id=end.id, code=data.code)
        .first()
    )
    if exists is not None:
        raise _error("route_exists", "This route already exists", status.HTTP_409_CONFLICT)
    return _save(db, DispatchRoute(**_scope(tenant), is_active=True, **data.model_dump()))


def update_route(db: Session, tenant: dict, route_id: int, data: RouteUpdate) -> DispatchRoute:
    row = _get(db, DispatchRoute, tenant, route_id, "Route")
    changes = data.model_dump(exclude_unset=True)
    low = changes.get("cycle_min_minutes", row.cycle_min_minutes)
    high = changes.get("cycle_max_minutes", row.cycle_max_minutes)
    if low is not None and high is not None and float(low) >= float(high):
        raise _error("cycle_limits", "The minimum cycle must be below the maximum")
    _apply(row, changes)
    return _save(db, row)


# ------------------------------------------------------------
# Delay reasons
# ------------------------------------------------------------

def list_reasons(db: Session, tenant: dict) -> list[DispatchDelayReason]:
    return (
        db.query(DispatchDelayReason)
        .filter_by(**_scope(tenant))
        .order_by(DispatchDelayReason.sort, DispatchDelayReason.id)
        .all()
    )


def create_reason(db: Session, tenant: dict, data: DelayReasonCreate) -> DispatchDelayReason:
    if _code_taken(db, DispatchDelayReason, tenant, data.code):
        raise _error("code_taken", f"Reason '{data.code}' already exists", status.HTTP_409_CONFLICT)
    return _save(db, DispatchDelayReason(**_scope(tenant), is_computed=False, is_active=True, **data.model_dump()))


# Computed reasons (queue, waiting) are worked out from the load log:
# only their names, order and on/off may change.
_COMPUTED_EDITABLE = {"name", "name_en", "sort", "is_active"}


def update_reason(db: Session, tenant: dict, reason_id: int, data: DelayReasonUpdate) -> DispatchDelayReason:
    row = _get(db, DispatchDelayReason, tenant, reason_id, "Delay reason")
    changes = data.model_dump(exclude_unset=True)
    if row.is_computed:
        locked = sorted(set(changes) - _COMPUTED_EDITABLE)
        if locked:
            raise _error(
                "computed_reason",
                f"This reason is computed from the load log; cannot change {', '.join(locked)}",
            )
    _apply(row, changes)
    return _save(db, row)


# ------------------------------------------------------------
# Alert rules
# ------------------------------------------------------------

_DEFAULT_PARAMS = {key: params for key, params, *_ in ALERT_RULES}


def serialize_rule(row: DispatchAlertRule) -> dict:
    return {
        "id": row.id,
        "rule_key": row.rule_key,
        "params": row.params or {},
        "severity": row.severity,
        "recipient_roles": row.recipient_roles or [],
        "recipient_emails": row.recipient_emails or [],
        "channels": row.channels or [],
        "requires": row.requires,
        "is_active": row.is_active,
        "unavailable_channels": [c for c in (row.channels or []) if c in UNAVAILABLE_CHANNELS],
    }


def list_rules(db: Session, tenant: dict) -> list[dict]:
    order = {key: i for i, key in enumerate(_DEFAULT_PARAMS)}
    rows = db.query(DispatchAlertRule).filter_by(**_scope(tenant)).all()
    rows.sort(key=lambda r: order.get(r.rule_key, len(order)))
    return [serialize_rule(r) for r in rows]


def update_rule(db: Session, tenant: dict, rule_key: str, data: AlertRuleUpdate) -> dict:
    row = db.query(DispatchAlertRule).filter_by(**_scope(tenant), rule_key=rule_key).first()
    if row is None:
        raise _error("not_found", "Alert rule not found", status.HTTP_404_NOT_FOUND)
    changes = data.model_dump(exclude_unset=True)
    if "params" in changes:
        expected = set(_DEFAULT_PARAMS.get(rule_key, {}))
        given = set(changes["params"])
        if given != expected:
            raise _error(
                "rule_params",
                f"{rule_key} takes exactly these thresholds: {', '.join(sorted(expected))}",
            )
        changes["params"] = {**(row.params or {}), **changes["params"]}
    _apply(row, changes)
    return serialize_rule(_save(db, row))


# ------------------------------------------------------------
# Equipment (shared registry), data sources, summary
# ------------------------------------------------------------

def _uses_fuel(row: Equipment) -> bool:
    return any(
        getattr(row, field) is not None
        for field in ("fuel_tank_l", "baseline_lph")
    )


def list_equipment(db: Session, tenant: dict) -> list[dict]:
    fuel_on = is_module_enabled(db, tenant["company_id"], tenant["mine_id"], "fuel")
    rows = (
        db.query(Equipment)
        .filter(Equipment.company_id == tenant["company_id"], Equipment.mine_id == tenant["mine_id"])
        .order_by(Equipment.code)
        .all()
    )
    out = []
    for row in rows:
        modules = []
        if row.dispatch_role:
            modules.append("dispatch")
        if fuel_on and _uses_fuel(row):
            modules.append("fuel")
        out.append({
            "id": row.id,
            "code": row.code,
            "model": row.model,
            "equipment_class": row.equipment_class,
            "dispatch_role": row.dispatch_role,
            "nominal_payload_t": float(row.nominal_payload_t) if row.nominal_payload_t is not None else None,
            "has_driver_phone": bool(row.has_driver_phone),
            "is_active": row.is_active,
            "modules": modules,
        })
    return out


def _role_count(db: Session, tenant: dict, role: str) -> int:
    return (
        db.query(func.count(Equipment.id))
        .filter(
            Equipment.company_id == tenant["company_id"],
            Equipment.mine_id == tenant["mine_id"],
            Equipment.is_active.is_(True),
            Equipment.dispatch_role == role,
        )
        .scalar()
    )


def data_sources(db: Session, tenant: dict) -> list[dict]:
    """
    Board 08 data sources card. Phone, import and connector status are
    reported honestly: what this release cannot connect yet says so.
    """

    trucks = _role_count(db, tenant, "haul")
    with_phone = (
        db.query(func.count(Equipment.id))
        .filter(
            Equipment.company_id == tenant["company_id"],
            Equipment.mine_id == tenant["mine_id"],
            Equipment.is_active.is_(True),
            Equipment.dispatch_role == "haul",
            Equipment.has_driver_phone.is_(True),
        )
        .scalar()
    )
    fuel_on = is_module_enabled(db, tenant["company_id"], tenant["mine_id"], "fuel")
    return [
        {"key": "checker_phone", "status": "not_built", "phase": "D6"},
        {"key": "driver_phone", "status": "not_built", "phase": "D6",
         "detail": {"trucks_with_phone": with_phone, "trucks": trucks}},
        {"key": "excel_import", "status": "not_built", "phase": "D3"},
        {"key": "gps", "status": "not_connected", "phase": "phase_2"},
        {"key": "crusher_scale", "status": "not_connected", "phase": "phase_2"},
        {"key": "fuel_module", "status": "connected" if fuel_on else "not_licensed"},
    ]


def setup_summary(db: Session, tenant: dict) -> dict:
    def count(model, *criteria):
        return (
            db.query(func.count(model.id))
            .filter(model.company_id == tenant["company_id"], model.mine_id == tenant["mine_id"], *criteria)
            .scalar()
        )

    points = {
        kind: count(DispatchPoint, DispatchPoint.kind == kind, DispatchPoint.status != "inactive")
        for kind in ("load", "dump")
    }
    summary = {
        "shift_patterns": count(DispatchShiftPattern, DispatchShiftPattern.is_active.is_(True)),
        "crews": count(DispatchCrew, DispatchCrew.is_active.is_(True)),
        "materials": count(DispatchMaterial, DispatchMaterial.is_active.is_(True)),
        "load_factors": count(DispatchLoadFactor, DispatchLoadFactor.is_void.is_(False)),
        "points": points,
        "routes": count(DispatchRoute, DispatchRoute.is_active.is_(True)),
        "delay_reasons": count(DispatchDelayReason, DispatchDelayReason.is_active.is_(True)),
        "alert_rules": count(DispatchAlertRule),
        "haul_trucks": _role_count(db, tenant, "haul"),
        "loading_units": _role_count(db, tenant, "load"),
    }
    needs = (
        ("shift_patterns", summary["shift_patterns"]),
        ("materials", summary["materials"]),
        ("load_factors", summary["load_factors"]),
        ("load_points", points["load"]),
        ("dump_points", points["dump"]),
        ("routes", summary["routes"]),
        ("delay_reasons", summary["delay_reasons"]),
        ("haul_trucks", summary["haul_trucks"]),
        ("loading_units", summary["loading_units"]),
    )
    summary["missing"] = [key for key, n in needs if not n]
    return summary


def _user_name(user) -> Optional[str]:
    if user is None:
        return None
    return getattr(user, "full_name", None) or getattr(user, "email", None)
