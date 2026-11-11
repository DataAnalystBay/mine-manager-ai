"""
Mine Dispatch setup API (board 08), Phase D1.

Every route needs the Dispatch licence. Reading needs a desktop role
(require_dispatch_reader); changing setup needs an administrator, and
every change is written to the audit log.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import require_administrator, require_dispatch_reader
from app.database import get_db
from app.models.user import User
from app.schemas.dispatch import (
    AlertRuleResponse,
    AlertRuleUpdate,
    CrewCreate,
    CrewResponse,
    CrewUpdate,
    CurrentFactorResponse,
    DataSourceResponse,
    DefaultsResponse,
    DelayReasonCreate,
    DelayReasonResponse,
    DelayReasonUpdate,
    DispatchEquipmentResponse,
    LoadFactorCreate,
    LoadFactorResponse,
    MaterialCreate,
    MaterialResponse,
    MaterialUpdate,
    PointCreate,
    PointKind,
    PointResponse,
    PointUpdate,
    RouteCreate,
    RouteResponse,
    RouteUpdate,
    SettingsResponse,
    SettingsUpdate,
    SetupSummaryResponse,
    ShiftPatternCreate,
    ShiftPatternResponse,
    ShiftPatternUpdate,
    VoidRequest,
)
from app.services.audit_log_service import log_audit
from app.services.dispatch import defaults, setup_service
from app.services.fuel.common import utc_now
from app.services.module_license_service import require_module


logger = logging.getLogger(__name__)

dispatch_tenant = require_module("dispatch")

router = APIRouter(
    prefix="/api/dispatch",
    tags=["Mine Dispatch · Setup"],
)


def _audit(db: Session, user: User, action: str, entity_id, name: str, description: str) -> None:
    try:
        log_audit(
            db=db,
            company_id=user.company_id,
            actor_user=user,
            action=action,
            entity_type="DISPATCH_SETUP",
            entity_id=entity_id,
            entity_name=name,
            description=description,
        )
    except Exception:  # an audit failure must not undo a saved record
        logger.exception("Audit log failed for %s %s", action, entity_id)


def _fields(data) -> str:
    return ", ".join(sorted(data.model_dump(exclude_unset=True))) or "nothing"


# ------------------------------------------------------------
# Summary and defaults
# ------------------------------------------------------------

@router.get("/setup/summary", response_model=SetupSummaryResponse)
def read_summary(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return setup_service.setup_summary(db, tenant)


@router.post("/setup/defaults", response_model=DefaultsResponse)
def add_defaults(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    added = defaults.ensure_defaults(db, tenant)
    if any(added.values()):
        detail = ", ".join(f"{key} {n}" for key, n in added.items() if n)
        _audit(db, current_user, "CREATE_DISPATCH_DEFAULTS", None, "Dispatch defaults", f"Added {detail}")
    return {"added": added}


@router.get("/data-sources", response_model=list[DataSourceResponse])
def read_data_sources(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return setup_service.data_sources(db, tenant)


@router.get("/equipment", response_model=list[DispatchEquipmentResponse])
def read_equipment(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    """The shared registry as Dispatch shows it. Change rows through /api/equipment."""

    return setup_service.list_equipment(db, tenant)


# ------------------------------------------------------------
# Settings
# ------------------------------------------------------------

@router.get("/settings", response_model=SettingsResponse)
def read_settings(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return setup_service.get_settings(db, tenant)


@router.put("/settings", response_model=SettingsResponse)
def change_settings(
    data: SettingsUpdate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.update_settings(db, tenant, data)
    _audit(db, current_user, "UPDATE_DISPATCH_SETTINGS", row.id, "Dispatch settings", f"Changed {_fields(data)}")
    return row


# ------------------------------------------------------------
# Shift patterns and crews
# ------------------------------------------------------------

@router.get("/shift-patterns", response_model=list[ShiftPatternResponse])
def read_patterns(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return setup_service.list_patterns(db, tenant)


@router.post("/shift-patterns", response_model=ShiftPatternResponse, status_code=201)
def add_pattern(
    data: ShiftPatternCreate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.create_pattern(db, tenant, data)
    _audit(db, current_user, "CREATE_DISPATCH_SHIFT_PATTERN", row["id"], row["code"], f"Added shift {row['code']}")
    return row


@router.patch("/shift-patterns/{pattern_id}", response_model=ShiftPatternResponse)
def edit_pattern(
    pattern_id: int,
    data: ShiftPatternUpdate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.update_pattern(db, tenant, pattern_id, data)
    _audit(db, current_user, "UPDATE_DISPATCH_SHIFT_PATTERN", row["id"], row["code"], f"Changed {_fields(data)}")
    return row


@router.get("/crews", response_model=list[CrewResponse])
def read_crews(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return setup_service.list_crews(db, tenant)


@router.post("/crews", response_model=CrewResponse, status_code=201)
def add_crew(
    data: CrewCreate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.create_crew(db, tenant, data)
    _audit(db, current_user, "CREATE_DISPATCH_CREW", row.id, row.code, f"Added crew {row.code}")
    return row


@router.patch("/crews/{crew_id}", response_model=CrewResponse)
def edit_crew(
    crew_id: int,
    data: CrewUpdate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.update_crew(db, tenant, crew_id, data)
    _audit(db, current_user, "UPDATE_DISPATCH_CREW", row.id, row.code, f"Changed {_fields(data)}")
    return row


# ------------------------------------------------------------
# Materials and load factors
# ------------------------------------------------------------

@router.get("/materials", response_model=list[MaterialResponse])
def read_materials(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return setup_service.list_materials(db, tenant)


@router.post("/materials", response_model=MaterialResponse, status_code=201)
def add_material(
    data: MaterialCreate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.create_material(db, tenant, data)
    _audit(db, current_user, "CREATE_DISPATCH_MATERIAL", row.id, row.code, f"Added material {row.code}")
    return row


@router.patch("/materials/{material_id}", response_model=MaterialResponse)
def edit_material(
    material_id: int,
    data: MaterialUpdate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.update_material(db, tenant, material_id, data)
    _audit(db, current_user, "UPDATE_DISPATCH_MATERIAL", row.id, row.code, f"Changed {_fields(data)}")
    return row


@router.get("/load-factors", response_model=list[LoadFactorResponse])
def read_load_factors(
    material_id: Optional[int] = Query(None),
    truck_model: Optional[str] = Query(None, max_length=120),
    include_void: bool = Query(True),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return setup_service.list_load_factors(
        db, tenant, material_id=material_id, truck_model=truck_model, include_void=include_void
    )


@router.get("/load-factors/current", response_model=CurrentFactorResponse)
def read_current_factor(
    material_id: int = Query(...),
    truck_model: str = Query(..., min_length=1, max_length=120),
    on_date: date = Query(...),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    row = setup_service.factor_for(db, tenant, material_id, truck_model.strip(), on_date)
    return {
        "material_id": material_id,
        "truck_model": truck_model.strip(),
        "on_date": on_date,
        "factor": row,
        "missing": row is None,
    }


@router.post("/load-factors", response_model=LoadFactorResponse, status_code=201)
def add_load_factor(
    data: LoadFactorCreate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.create_load_factor(db, tenant, data, current_user)
    _audit(
        db, current_user, "CREATE_DISPATCH_LOAD_FACTOR", row.id, f"{row.truck_model} · material {row.material_id}",
        f"{float(row.tonnes):g} t per trip from {row.valid_from.isoformat()} ({row.source or 'no source'})",
    )
    return row


@router.post("/load-factors/{factor_id}/void", response_model=LoadFactorResponse)
def void_load_factor(
    factor_id: int,
    data: VoidRequest,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.void_load_factor(db, tenant, factor_id, data.reason, current_user, utc_now())
    _audit(
        db, current_user, "VOID_DISPATCH_LOAD_FACTOR", row.id, f"{row.truck_model} · material {row.material_id}",
        f"Voided {float(row.tonnes):g} t from {row.valid_from.isoformat()}: {data.reason}",
    )
    return row


# ------------------------------------------------------------
# Points and routes
# ------------------------------------------------------------

@router.get("/points", response_model=list[PointResponse])
def read_points(
    kind: Optional[PointKind] = Query(None),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return setup_service.list_points(db, tenant, kind)


@router.post("/points", response_model=PointResponse, status_code=201)
def add_point(
    data: PointCreate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.create_point(db, tenant, data)
    _audit(db, current_user, "CREATE_DISPATCH_POINT", row.id, row.code, f"Added {row.kind} point {row.code}")
    return row


@router.patch("/points/{point_id}", response_model=PointResponse)
def edit_point(
    point_id: int,
    data: PointUpdate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.update_point(db, tenant, point_id, data)
    _audit(db, current_user, "UPDATE_DISPATCH_POINT", row.id, row.code, f"Changed {_fields(data)}")
    return row


@router.get("/routes", response_model=list[RouteResponse])
def read_routes(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return setup_service.list_routes(db, tenant)


@router.post("/routes", response_model=RouteResponse, status_code=201)
def add_route(
    data: RouteCreate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.create_route(db, tenant, data)
    _audit(db, current_user, "CREATE_DISPATCH_ROUTE", row.id, row.code, f"Added route {row.code}")
    return row


@router.patch("/routes/{route_id}", response_model=RouteResponse)
def edit_route(
    route_id: int,
    data: RouteUpdate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.update_route(db, tenant, route_id, data)
    _audit(db, current_user, "UPDATE_DISPATCH_ROUTE", row.id, row.code, f"Changed {_fields(data)}")
    return row


# ------------------------------------------------------------
# Delay reasons and alert rules
# ------------------------------------------------------------

@router.get("/delay-reasons", response_model=list[DelayReasonResponse])
def read_reasons(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return setup_service.list_reasons(db, tenant)


@router.post("/delay-reasons", response_model=DelayReasonResponse, status_code=201)
def add_reason(
    data: DelayReasonCreate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.create_reason(db, tenant, data)
    _audit(db, current_user, "CREATE_DISPATCH_DELAY_REASON", row.id, row.code, f"Added reason {row.code} ({row.category})")
    return row


@router.patch("/delay-reasons/{reason_id}", response_model=DelayReasonResponse)
def edit_reason(
    reason_id: int,
    data: DelayReasonUpdate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.update_reason(db, tenant, reason_id, data)
    _audit(db, current_user, "UPDATE_DISPATCH_DELAY_REASON", row.id, row.code, f"Changed {_fields(data)}")
    return row


@router.get("/alert-rules", response_model=list[AlertRuleResponse])
def read_rules(
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    return setup_service.list_rules(db, tenant)


@router.patch("/alert-rules/{rule_key}", response_model=AlertRuleResponse)
def edit_rule(
    rule_key: str,
    data: AlertRuleUpdate,
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = setup_service.update_rule(db, tenant, rule_key, data)
    _audit(db, current_user, "UPDATE_DISPATCH_ALERT_RULE", row["id"], rule_key, f"Changed {_fields(data)}")
    return row
