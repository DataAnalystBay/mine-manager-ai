"""
End of shift (board M6).

A shift covers everything since the attendant's previous close, or
since midnight (site time) if they have not closed one today.
For each tank the attendant dispensed from, the balance uses every
movement on that tank in the window (other attendants included):

    expected = opening dip + deliveries − fills − transfers out + transfers in
    variance = closing dip − expected

The close is refused until every one of those tanks has a dip taken
after the attendant's last fill from it.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.dependencies import ROLE_FUEL_ATTENDANT, normalize_role
from app.models.fuel import FuelShiftClose, FuelTankDip, FuelTransaction
from app.models.user import User
from app.schemas.fuel import ShiftCloseRequest
from app.services.fuel.common import as_utc, local_date, local_day_bounds, site_zone, user_name
from app.services.fuel.reconciliation import movements_between, reconcile
from app.services.fuel.setup_service import get_settings, get_tank

FUEL_ROLES = {ROLE_FUEL_ATTENDANT, "superintendent", "mine manager", "general manager", "administrator"}


def shift_start(db: Session, tenant: dict, user, now: datetime) -> datetime:
    zone = site_zone(get_settings(db, tenant).timezone)
    midnight = local_day_bounds(local_date(now, zone), zone)[0]
    last_close = (
        db.query(func.max(FuelShiftClose.closed_at))
        .filter(
            FuelShiftClose.company_id == tenant["company_id"],
            FuelShiftClose.mine_id == tenant["mine_id"],
            FuelShiftClose.attendant_user_id == getattr(user, "id", None),
        )
        .scalar()
    )
    if last_close is not None and as_utc(last_close) > midnight:
        return as_utc(last_close)
    return midnight


def _dip_at_or_before(db: Session, tenant: dict, tank_id: int, moment: datetime) -> Optional[FuelTankDip]:
    return (
        db.query(FuelTankDip)
        .filter(
            FuelTankDip.company_id == tenant["company_id"],
            FuelTankDip.mine_id == tenant["mine_id"],
            FuelTankDip.tank_id == tank_id,
            FuelTankDip.is_void.is_(False),
            FuelTankDip.measured_at <= moment,
        )
        .order_by(FuelTankDip.measured_at.desc(), FuelTankDip.id.desc())
        .first()
    )


def _dip_after(db: Session, tenant: dict, tank_id: int, moment: datetime) -> Optional[FuelTankDip]:
    return (
        db.query(FuelTankDip)
        .filter(
            FuelTankDip.company_id == tenant["company_id"],
            FuelTankDip.mine_id == tenant["mine_id"],
            FuelTankDip.tank_id == tank_id,
            FuelTankDip.is_void.is_(False),
            FuelTankDip.measured_at >= moment,
        )
        .order_by(FuelTankDip.measured_at.desc(), FuelTankDip.id.desc())
        .first()
    )


def current_shift(db: Session, tenant: dict, user, now: datetime) -> dict:
    settings = get_settings(db, tenant)
    start = shift_start(db, tenant, user, now)

    fills = (
        db.query(FuelTransaction)
        .filter(
            FuelTransaction.company_id == tenant["company_id"],
            FuelTransaction.mine_id == tenant["mine_id"],
            FuelTransaction.txn_type == "fill",
            FuelTransaction.status != "void",
            FuelTransaction.attendant_user_id == getattr(user, "id", None),
            FuelTransaction.occurred_at > start,
            FuelTransaction.occurred_at <= now,
        )
        .order_by(FuelTransaction.occurred_at.asc())
        .all()
    )

    per_tank: dict[int, dict] = {}
    for fill in fills:
        entry = per_tank.setdefault(
            fill.tank_id,
            {"fills": 0, "litres": Decimal("0"), "first_fill_at": as_utc(fill.occurred_at), "last_fill_at": None},
        )
        entry["fills"] += 1
        entry["litres"] += Decimal(fill.litres)
        entry["last_fill_at"] = as_utc(fill.occurred_at)

    lines = []
    for tank_id, mine in per_tank.items():
        tank = get_tank(db, tenant, tank_id)
        # Opening: the latest dip before this attendant's first fill from the tank.
        opening = _dip_at_or_before(db, tenant, tank_id, mine["first_fill_at"])
        closing = _dip_after(db, tenant, tank_id, mine["last_fill_at"])
        line = {
            "tank_id": tank_id,
            "tank_code": tank.code,
            "my_fills": mine["fills"],
            "my_litres": float(mine["litres"]),
            "opening_litres": float(opening.litres) if opening else None,
            "opening_at": as_utc(opening.measured_at) if opening else None,
            "closing_litres": float(closing.litres) if closing else None,
            "closing_at": as_utc(closing.measured_at) if closing else None,
            "closing_dip_id": closing.id if closing else None,
            "needs_closing_dip": closing is None,
        }
        if opening is not None:
            until = as_utc(closing.measured_at) if closing else now
            moves = movements_between(db, tenant, tank_id, as_utc(opening.measured_at), until)
            if closing is not None:
                line.update(reconcile(Decimal(opening.litres), Decimal(closing.litres), moves, settings.stock_tolerance_pct))
            else:
                expected = Decimal(opening.litres) + moves.receipts - moves.fills - moves.transfers_out + moves.transfers_in
                line.update({
                    "receipts": float(moves.receipts),
                    "fills": float(moves.fills),
                    "transfers_out": float(moves.transfers_out),
                    "transfers_in": float(moves.transfers_in),
                    "expected": float(expected),
                })
        lines.append(line)

    lines.sort(key=lambda item: item["tank_code"])
    return {
        "started_at": start,
        "now": now,
        "fills": len(fills),
        "litres": float(sum((Decimal(f.litres) for f in fills), Decimal("0"))),
        "needs_review": sum(1 for f in fills if f.status == "needs_review"),
        "lines": lines,
        "can_close": bool(fills) and all(not line["needs_closing_dip"] for line in lines),
    }


def handover_candidates(db: Session, user) -> list[dict]:
    people = []
    for other in db.query(User).filter(User.company_id == user.company_id).order_by(User.full_name).all():
        if other.id == getattr(user, "id", None) or not other.is_active:
            continue
        if normalize_role(other.role) in FUEL_ROLES:
            people.append({"id": other.id, "name": other.full_name or other.email, "role": other.role})
    return people


def close_shift(db: Session, tenant: dict, data: ShiftCloseRequest, user, now: datetime) -> FuelShiftClose:
    summary = current_shift(db, tenant, user, now)
    if summary["fills"] == 0:
        raise HTTPException(status_code=422, detail={"code": "shift_empty", "message": "No fills recorded in this shift"})
    if not summary["can_close"]:
        missing = [line["tank_code"] for line in summary["lines"] if line["needs_closing_dip"]]
        raise HTTPException(
            status_code=422,
            detail={"code": "closing_dip_required", "message": f"Closing dip needed for: {', '.join(missing)}"},
        )

    handover_name = None
    if data.handover_to_user_id is not None:
        other = db.query(User).filter(User.id == data.handover_to_user_id, User.company_id == user.company_id).first()
        if other is None:
            raise HTTPException(status_code=422, detail={"code": "handover_unknown", "message": "That person was not found"})
        handover_name = other.full_name or other.email

    meters = {item.tank_id: item for item in data.lines}
    lines = []
    for line in summary["lines"]:
        entry = {key: (value.isoformat() if isinstance(value, datetime) else value) for key, value in line.items()}
        reading = meters.get(line["tank_id"])
        if reading is not None:
            entry["totalizer_start"] = reading.totalizer_start
            entry["totalizer_end"] = reading.totalizer_end
            if reading.totalizer_start is not None and reading.totalizer_end is not None:
                entry["totalizer_litres"] = round(reading.totalizer_end - reading.totalizer_start, 1)
        lines.append(entry)

    row = FuelShiftClose(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        attendant_user_id=getattr(user, "id", None),
        attendant_name=user_name(user),
        started_at=summary["started_at"],
        closed_at=now,
        handover_to_user_id=data.handover_to_user_id,
        handover_to_name=handover_name,
        lines=lines,
        fills=summary["fills"],
        litres=summary["litres"],
        note=data.note or None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_closes(db: Session, tenant: dict, limit: int = 30) -> list[FuelShiftClose]:
    return (
        db.query(FuelShiftClose)
        .filter(FuelShiftClose.company_id == tenant["company_id"], FuelShiftClose.mine_id == tenant["mine_id"])
        .order_by(FuelShiftClose.closed_at.desc())
        .limit(limit)
        .all()
    )
