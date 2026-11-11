"""
Fuel fills: live check, save, list, correct with a reason, history
and the attendant's day (boards 02, M1, M2, M3).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.equipment import Equipment
from app.models.fuel import (
    FuelPrice,
    FuelTank,
    FuelTransaction,
    FuelTransactionRevision,
)
from app.schemas.fuel import CorrectionRequest, FillCheckRequest, FillCreate
from app.services.equipment_service import get_equipment
from app.services.fuel import validation as rules
from app.services.fuel.common import (
    as_utc,
    dec,
    local_date,
    local_day_bounds,
    num,
    site_zone,
    user_name,
)
from app.services.fuel.setup_service import get_settings, get_tank


BLOCK_MESSAGES = {
    rules.BLOCK_LITRES_NOT_POSITIVE: "Litres must be more than zero",
    rules.BLOCK_OVER_TANK_CAPACITY: "The litres are more than this machine's fuel tank holds",
    rules.BLOCK_METER_REQUIRED: "Enter the meter reading, or tick that the meter is broken",
    rules.BLOCK_IN_FUTURE: "The fill time is in the future",
}

KNOWN_FLAGS = rules.ALL_FLAGS

EDITABLE_FIELDS = (
    "equipment_id",
    "tank_id",
    "litres",
    "hour_meter",
    "odometer",
    "meter_broken",
    "occurred_at",
    "operator_ref",
    "note",
)


def _scoped(db: Session, tenant: dict):
    return db.query(FuelTransaction).filter(
        FuelTransaction.company_id == tenant["company_id"],
        FuelTransaction.mine_id == tenant["mine_id"],
    )


def _meter_column(equipment: Equipment):
    return FuelTransaction.odometer if equipment.usage_meter == "km" else FuelTransaction.hour_meter


def _meter_value(equipment: Equipment, hour_meter, odometer) -> Optional[Decimal]:
    return dec(odometer) if equipment.usage_meter == "km" else dec(hour_meter)


# ------------------------------------------------------------
# Check
# ------------------------------------------------------------

def _run_check(
    db: Session,
    tenant: dict,
    *,
    equipment: Equipment,
    occurred_at: datetime,
    litres,
    hour_meter,
    odometer,
    meter_broken: bool,
    now: datetime,
    exclude_id: Optional[int] = None,
    recorded_at: Optional[datetime] = None,
):
    settings = get_settings(db, tenant)
    meter_col = _meter_column(equipment)

    previous_q = _scoped(db, tenant).filter(
        FuelTransaction.txn_type == "fill",
        FuelTransaction.status != "void",
        FuelTransaction.equipment_id == equipment.id,
        FuelTransaction.occurred_at < occurred_at,
        FuelTransaction.meter_broken.is_(False),
        meter_col.isnot(None),
    )
    if exclude_id is not None:
        previous_q = previous_q.filter(FuelTransaction.id != exclude_id)
    previous_row = previous_q.order_by(
        FuelTransaction.occurred_at.desc(),
        FuelTransaction.id.desc(),
    ).first()

    window = timedelta(minutes=int(settings.duplicate_window_min))
    nearby_q = _scoped(db, tenant).filter(
        FuelTransaction.txn_type == "fill",
        FuelTransaction.status != "void",
        FuelTransaction.equipment_id == equipment.id,
        FuelTransaction.occurred_at >= occurred_at - window,
        FuelTransaction.occurred_at <= occurred_at + window,
    )
    if exclude_id is not None:
        nearby_q = nearby_q.filter(FuelTransaction.id != exclude_id)

    previous = None
    if previous_row is not None:
        previous = rules.PriorFill(
            occurred_at=as_utc(previous_row.occurred_at),
            litres=dec(previous_row.litres),
            meter=_meter_value(equipment, previous_row.hour_meter, previous_row.odometer),
        )

    nearby = [
        rules.PriorFill(
            occurred_at=as_utc(row.occurred_at),
            litres=dec(row.litres),
            meter=_meter_value(equipment, row.hour_meter, row.odometer),
        )
        for row in nearby_q.all()
    ]

    result = rules.check_fill(
        fill=rules.FillInput(
            occurred_at=occurred_at,
            litres=dec(litres),
            meter=_meter_value(equipment, hour_meter, odometer),
            meter_broken=bool(meter_broken),
        ),
        equipment=rules.EquipmentInfo(
            fuel_tank_l=dec(equipment.fuel_tank_l),
            usage_meter=equipment.usage_meter,
            baseline_lph=dec(equipment.baseline_lph),
        ),
        previous=previous,
        nearby=nearby,
        rules=rules.FillRules(
            duplicate_window_min=int(settings.duplicate_window_min),
            late_entry_hours=int(settings.late_entry_hours),
        ),
        now=now,
        recorded_at=recorded_at,
    )

    previous_out = None
    if previous is not None:
        previous_out = {
            "occurred_at": previous.occurred_at,
            "litres": num(previous.litres),
            "meter": num(previous.meter),
        }

    return result, previous_out


def _resolve_occurred_at(db: Session, tenant: dict, value: Optional[datetime], now: datetime) -> datetime:
    if value is None:
        return now
    zone = site_zone(get_settings(db, tenant).timezone)
    return as_utc(value, zone)


def _active_equipment(db: Session, tenant: dict, equipment_id: int) -> Equipment:
    equipment = get_equipment(db, tenant, equipment_id)
    if not equipment.is_active:
        raise HTTPException(
            status_code=422,
            detail={"code": "equipment_inactive", "message": "This machine is not active"},
        )
    return equipment


def _active_tank(db: Session, tenant: dict, tank_id: int) -> FuelTank:
    tank = get_tank(db, tenant, tank_id)
    if not tank.is_active:
        raise HTTPException(
            status_code=422,
            detail={"code": "tank_inactive", "message": "This tank is not active"},
        )
    return tank


def check_fill(db: Session, tenant: dict, data: FillCheckRequest, now: datetime) -> dict:
    equipment = _active_equipment(db, tenant, data.equipment_id)
    _active_tank(db, tenant, data.tank_id)
    occurred_at = _resolve_occurred_at(db, tenant, data.occurred_at, now)

    result, previous = _run_check(
        db,
        tenant,
        equipment=equipment,
        occurred_at=occurred_at,
        litres=data.litres,
        hour_meter=data.hour_meter,
        odometer=data.odometer,
        meter_broken=data.meter_broken,
        now=now,
    )

    payload = result.as_dict()
    payload["previous"] = previous
    return payload


def _blocked(code: str) -> HTTPException:
    return HTTPException(
        status_code=422,
        detail={"code": code, "message": BLOCK_MESSAGES.get(code, code)},
    )


# ------------------------------------------------------------
# Create
# ------------------------------------------------------------

def _queued_check(db: Session, row: FuelTransaction) -> dict:
    """The check result for a fill the phone had already sent."""

    unit = db.query(Equipment).filter(Equipment.id == row.equipment_id).first()
    per_km = bool(unit is not None and unit.usage_meter == "km")
    return {
        "blocked": False,
        "block_code": None,
        "flags": list(row.flags or []),
        "status": row.status,
        "rate_unit": "l_per_100km" if per_km else "l_per_h",
        "previous": None,
        "duplicate_of_queue": True,
    }


def find_by_client_ref(db: Session, tenant: dict, client_ref: Optional[str]) -> Optional[FuelTransaction]:
    if not client_ref:
        return None
    return _scoped(db, tenant).filter(FuelTransaction.client_ref == client_ref).first()


def create_fill(db: Session, tenant: dict, data: FillCreate, user, now: datetime):
    """Save a fill. A phone resending an offline fill (same client_ref)
    gets the record already saved back instead of a second one."""

    existing = find_by_client_ref(db, tenant, data.client_ref)
    if existing is not None:
        return existing, _queued_check(db, existing)

    equipment = _active_equipment(db, tenant, data.equipment_id)
    tank = _active_tank(db, tenant, data.tank_id)
    occurred_at = _resolve_occurred_at(db, tenant, data.occurred_at, now)
    recorded_at = as_utc(data.recorded_at) if data.recorded_at else None

    result, previous = _run_check(
        db,
        tenant,
        equipment=equipment,
        occurred_at=occurred_at,
        litres=data.litres,
        hour_meter=data.hour_meter,
        odometer=data.odometer,
        meter_broken=data.meter_broken,
        now=now,
        recorded_at=recorded_at,
    )

    if result.blocked:
        raise _blocked(result.block_code)

    row = FuelTransaction(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        txn_type="fill",
        occurred_at=occurred_at,
        equipment_id=equipment.id,
        tank_id=tank.id,
        litres=data.litres,
        hour_meter=data.hour_meter,
        odometer=data.odometer,
        meter_broken=data.meter_broken,
        operator_ref=(data.operator_ref or None),
        note=(data.note or None),
        attendant_user_id=getattr(user, "id", None),
        attendant_name=user_name(user),
        created_by_user_id=getattr(user, "id", None),
        source=data.source,
        status=result.status,
        flags=list(result.flags),
        client_ref=data.client_ref or None,
        recorded_at=recorded_at,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:  # the same offline fill arriving twice at once
        db.rollback()
        existing = find_by_client_ref(db, tenant, data.client_ref)
        if existing is None:
            raise
        return existing, _queued_check(db, existing)
    db.refresh(row)

    check = result.as_dict()
    check["previous"] = previous
    return row, check


# ------------------------------------------------------------
# Read
# ------------------------------------------------------------

def get_transaction(db: Session, tenant: dict, transaction_id: int) -> FuelTransaction:
    row = _scoped(db, tenant).filter(FuelTransaction.id == transaction_id).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fuel record not found",
        )
    return row


def _lookup_maps(db: Session, tenant: dict, rows: list[FuelTransaction]):
    equipment_ids = {r.equipment_id for r in rows if r.equipment_id}
    tank_ids = {r.tank_id for r in rows if r.tank_id} | {r.dest_tank_id for r in rows if r.dest_tank_id}

    equipment_map = {}
    if equipment_ids:
        for e in db.query(Equipment).filter(
            Equipment.company_id == tenant["company_id"],
            Equipment.mine_id == tenant["mine_id"],
            Equipment.id.in_(equipment_ids),
        ):
            equipment_map[e.id] = e

    tank_map = {}
    if tank_ids:
        for t in db.query(FuelTank).filter(
            FuelTank.company_id == tenant["company_id"],
            FuelTank.mine_id == tenant["mine_id"],
            FuelTank.id.in_(tank_ids),
        ):
            tank_map[t.id] = t

    return equipment_map, tank_map


def _meter_since_last_map(db: Session, tenant: dict, ids: list[int]) -> dict[int, Optional[float]]:
    """Meter travelled since each fill's previous fill (fill-to-fill)."""

    if not ids:
        return {}

    t = FuelTransaction
    partition = dict(partition_by=t.equipment_id, order_by=(t.occurred_at, t.id))
    window = (
        select(
            t.id.label("id"),
            t.hour_meter.label("hour_meter"),
            t.odometer.label("odometer"),
            func.lag(t.hour_meter).over(**partition).label("prev_hour"),
            func.lag(t.odometer).over(**partition).label("prev_odo"),
        )
        .where(
            t.company_id == tenant["company_id"],
            t.mine_id == tenant["mine_id"],
            t.txn_type == "fill",
            t.status != "void",
            t.meter_broken.is_(False),
        )
        .subquery()
    )

    result: dict[int, Optional[float]] = {}
    for row in db.execute(select(window).where(window.c.id.in_(ids))):
        value = None
        if row.hour_meter is not None and row.prev_hour is not None:
            value = round(float(row.hour_meter) - float(row.prev_hour), 1)
        elif row.odometer is not None and row.prev_odo is not None:
            value = round(float(row.odometer) - float(row.prev_odo), 1)
        result[row.id] = value
    return result


def serialize_transaction(
    row: FuelTransaction,
    equipment_map: dict,
    tank_map: dict,
    meter_since_last: Optional[float] = None,
) -> dict:
    equipment = equipment_map.get(row.equipment_id)
    tank = tank_map.get(row.tank_id)
    return {
        "id": row.id,
        "txn_type": row.txn_type,
        "occurred_at": as_utc(row.occurred_at),
        "equipment_id": row.equipment_id,
        "equipment_code": equipment.code if equipment else None,
        "equipment_class": equipment.equipment_class if equipment else None,
        "tank_id": row.tank_id,
        "tank_code": tank.code if tank else None,
        "litres": num(row.litres),
        "hour_meter": num(row.hour_meter),
        "odometer": num(row.odometer),
        "meter_since_last": meter_since_last,
        "meter_broken": bool(row.meter_broken),
        "operator_ref": row.operator_ref,
        "attendant_name": row.attendant_name,
        "source": row.source,
        "status": row.status,
        "flags": list(row.flags or []),
        "note": row.note,
        "created_at": as_utc(row.created_at) if row.created_at else None,
        "dest_tank_id": row.dest_tank_id,
        "dest_tank_code": tank_map[row.dest_tank_id].code if row.dest_tank_id in tank_map else None,
        "supplier": row.supplier,
        "reference": row.reference,
        "invoiced_l": num(row.invoiced_l),
        "vehicle_plate": row.vehicle_plate,
        "driver_name": row.driver_name,
        "fuel_temperature_c": num(row.fuel_temperature_c),
    }


def serialize_rows(db: Session, tenant: dict, rows: list[FuelTransaction]) -> list[dict]:
    equipment_map, tank_map = _lookup_maps(db, tenant, rows)
    since = _meter_since_last_map(db, tenant, [r.id for r in rows])
    return [serialize_transaction(r, equipment_map, tank_map, since.get(r.id)) for r in rows]


def _filtered(
    db: Session,
    tenant: dict,
    *,
    txn_type: Optional[str],
    date_from: Optional[date],
    date_to: Optional[date],
    equipment_class: Optional[str],
    tank_id: Optional[int],
    source: Optional[str],
    status_filter: Optional[str],
    search: Optional[str],
    flag: Optional[str] = None,
):
    zone = site_zone(get_settings(db, tenant).timezone)
    query = _scoped(db, tenant)

    if txn_type:
        query = query.filter(FuelTransaction.txn_type == txn_type)
    if date_from:
        query = query.filter(FuelTransaction.occurred_at >= local_day_bounds(date_from, zone)[0])
    if date_to:
        query = query.filter(FuelTransaction.occurred_at < local_day_bounds(date_to, zone)[1])
    if tank_id:
        query = query.filter(
            or_(FuelTransaction.tank_id == tank_id, FuelTransaction.dest_tank_id == tank_id)
        )
    if flag:
        if flag not in KNOWN_FLAGS:
            raise HTTPException(status_code=422, detail={"code": "unknown_flag", "message": f"Unknown flag '{flag}'"})
        # flags is a JSON list; match the quoted code in its text form.
        query = query.filter(cast(FuelTransaction.flags, String).like(f'%"{flag}"%'))
    if source:
        query = query.filter(FuelTransaction.source == source)
    if status_filter:
        query = query.filter(FuelTransaction.status == status_filter)
    else:
        query = query.filter(FuelTransaction.status != "void")

    if equipment_class or search:
        query = query.outerjoin(Equipment, Equipment.id == FuelTransaction.equipment_id)
        if equipment_class:
            query = query.filter(Equipment.equipment_class == equipment_class)
        if search:
            pattern = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Equipment.code.ilike(pattern),
                    FuelTransaction.attendant_name.ilike(pattern),
                    FuelTransaction.operator_ref.ilike(pattern),
                    FuelTransaction.reference.ilike(pattern),
                )
            )

    return query


def _cost(db: Session, tenant: dict, query) -> tuple[Optional[float], Optional[float]]:
    """Cost uses the price in force on the day of each fill."""

    prices = (
        db.query(FuelPrice)
        .filter(
            FuelPrice.company_id == tenant["company_id"],
            FuelPrice.mine_id == tenant["mine_id"],
            FuelPrice.fuel_type == "diesel",
        )
        .order_by(FuelPrice.effective_from.asc())
        .all()
    )
    if not prices:
        return None, None

    zone = site_zone(get_settings(db, tenant).timezone)
    total = Decimal("0")
    for index, price in enumerate(prices):
        start = local_day_bounds(price.effective_from, zone)[0]
        period = query.filter(FuelTransaction.occurred_at >= start)
        if index + 1 < len(prices):
            end = local_day_bounds(prices[index + 1].effective_from, zone)[0]
            period = period.filter(FuelTransaction.occurred_at < end)
        litres = period.with_entities(func.coalesce(func.sum(FuelTransaction.litres), 0)).scalar()
        total += Decimal(str(litres)) * Decimal(price.price_per_l)

    return float(total), float(prices[-1].price_per_l)


def list_transactions(
    db: Session,
    tenant: dict,
    *,
    txn_type: Optional[str] = "fill",
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    equipment_class: Optional[str] = None,
    tank_id: Optional[int] = None,
    source: Optional[str] = None,
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
    flag: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
) -> dict:
    query = _filtered(
        db,
        tenant,
        txn_type=txn_type,
        date_from=date_from,
        date_to=date_to,
        equipment_class=equipment_class,
        tank_id=tank_id,
        source=source,
        status_filter=status_filter,
        search=search,
        flag=flag,
    )

    total = query.count()
    rows = (
        query.order_by(FuelTransaction.occurred_at.desc(), FuelTransaction.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    fills_query = query.filter(FuelTransaction.txn_type == "fill")
    litres = fills_query.with_entities(func.coalesce(func.sum(FuelTransaction.litres), 0)).scalar()
    needs_review = query.filter(FuelTransaction.status == "needs_review").count()
    cost, price = _cost(db, tenant, fills_query)

    return {
        "items": serialize_rows(db, tenant, rows),
        "total": total,
        "page": page,
        "page_size": page_size,
        "summary": {
            "fills": fills_query.count(),
            "litres": float(litres or 0),
            "needs_review": needs_review,
            "price_per_l": price,
            "cost": cost,
        },
    }


# ------------------------------------------------------------
# Correct (reason required; the original is kept)
# ------------------------------------------------------------

def _snapshot(row: FuelTransaction) -> dict:
    out = {}
    for key in EDITABLE_FIELDS + ("status",):
        value = getattr(row, key)
        if isinstance(value, datetime):
            value = as_utc(value).isoformat()
        elif isinstance(value, Decimal):
            value = float(value)
        out[key] = value
    return out


def correct_transaction(
    db: Session,
    tenant: dict,
    transaction_id: int,
    data: CorrectionRequest,
    user,
    now: datetime,
) -> FuelTransaction:
    row = get_transaction(db, tenant, transaction_id)

    if row.status == "void":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This record was voided and cannot be changed",
        )

    before = _snapshot(row)
    changes = data.model_dump(exclude_unset=True, exclude={"reason", "void"})

    if not changes and not data.void:
        raise HTTPException(
            status_code=422,
            detail={"code": "no_changes", "message": "Nothing to change"},
        )

    occurred_at = as_utc(row.occurred_at)
    if "occurred_at" in changes and changes["occurred_at"] is not None:
        occurred_at = _resolve_occurred_at(db, tenant, changes["occurred_at"], now)
        changes["occurred_at"] = occurred_at

    if row.txn_type != "fill":
        # Deliveries and transfers: litres, time and note can be
        # corrected (or the record voided); fill rules do not apply.
        not_editable = set(changes) - {"litres", "occurred_at", "note"}
        if not_editable:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "field_not_editable",
                    "message": f"Cannot change {', '.join(sorted(not_editable))} on a {row.txn_type}",
                },
            )
        if data.void:
            row.status = "void"
        else:
            for key, value in changes.items():
                setattr(row, key, value)
            row.status = "corrected"
    elif data.void:
        row.status = "void"
    else:
        equipment = _active_equipment(db, tenant, changes.get("equipment_id", row.equipment_id))
        _active_tank(db, tenant, changes.get("tank_id", row.tank_id))
        merged = {key: changes.get(key, getattr(row, key)) for key in EDITABLE_FIELDS}
        result, _ = _run_check(
            db,
            tenant,
            equipment=equipment,
            occurred_at=occurred_at,
            litres=merged["litres"],
            hour_meter=merged["hour_meter"],
            odometer=merged["odometer"],
            meter_broken=bool(merged["meter_broken"]),
            # A correction is not a late entry: judge lateness on the
            # original entry time.
            now=as_utc(row.created_at) if row.created_at else now,
            exclude_id=row.id,
        )
        if result.blocked:
            raise _blocked(result.block_code)

        for key, value in changes.items():
            setattr(row, key, value)
        row.flags = list(result.flags)
        row.status = "corrected"

    after = _snapshot(row)

    db.add(
        FuelTransactionRevision(
            company_id=tenant["company_id"],
            mine_id=tenant["mine_id"],
            transaction_id=row.id,
            reason=data.reason,
            before=before,
            after=after,
            changed_by_user_id=getattr(user, "id", None),
            changed_by_name=user_name(user),
        )
    )
    db.commit()
    db.refresh(row)
    return row


def transaction_history(db: Session, tenant: dict, transaction_id: int) -> list[dict]:
    row = get_transaction(db, tenant, transaction_id)

    revisions = (
        db.query(FuelTransactionRevision)
        .filter(
            FuelTransactionRevision.company_id == tenant["company_id"],
            FuelTransactionRevision.mine_id == tenant["mine_id"],
            FuelTransactionRevision.transaction_id == row.id,
        )
        .order_by(FuelTransactionRevision.changed_at.desc(), FuelTransactionRevision.id.desc())
        .all()
    )

    entries = []
    for rev in revisions:
        diff = {
            key: {"from": rev.before.get(key), "to": rev.after.get(key)}
            for key in rev.after
            if rev.before.get(key) != rev.after.get(key)
        }
        entries.append({
            "kind": "corrected",
            "at": as_utc(rev.changed_at),
            "by": rev.changed_by_name,
            "reason": rev.reason,
            "changes": diff,
        })

    original = revisions[-1].before if revisions else _snapshot(row)
    entries.append({
        "kind": "created",
        "at": as_utc(row.created_at) if row.created_at else as_utc(row.occurred_at),
        "by": row.attendant_name,
        "source": row.source,
        "changes": {"litres": {"from": None, "to": original.get("litres")}},
    })
    return entries


# ------------------------------------------------------------
# The attendant's day (M3)
# ------------------------------------------------------------

def today_for_user(db: Session, tenant: dict, user, now: datetime) -> dict:
    zone = site_zone(get_settings(db, tenant).timezone)
    day = local_date(now, zone)
    start, end = local_day_bounds(day, zone)

    rows = (
        _scoped(db, tenant)
        .filter(
            FuelTransaction.txn_type == "fill",
            FuelTransaction.status != "void",
            FuelTransaction.attendant_user_id == getattr(user, "id", None),
            FuelTransaction.occurred_at >= start,
            FuelTransaction.occurred_at < end,
        )
        .order_by(FuelTransaction.occurred_at.desc(), FuelTransaction.id.desc())
        .all()
    )

    items = serialize_rows(db, tenant, rows)
    return {
        "date": day,
        "fills": len(rows),
        "litres": float(sum((Decimal(r.litres) for r in rows), Decimal("0"))),
        "needs_check": sum(1 for r in rows if r.status == "needs_review"),
        "items": items,
    }
