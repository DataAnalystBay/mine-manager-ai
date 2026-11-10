"""
Fuel actions and verified savings (Target Design board 06).

Board: Assigned → In progress → Measuring result → Verified.

A `fuel_rate` saving is measured from fills, exactly as the board says:
    before = the unit's L/h over the 14 days before the work started
    after  = the unit's L/h from the day the work was done, once there
             are at least `savings_min_days_after` days of fills
    saving = (before − after) × hours run after × fuel price
It is counted only after a Mine Manager (or above) signs it off.
`one_off` savings (e.g. a supplier credit) are confirmed as an amount;
`none` is a data check with no saving.

When the mine also has Core, every fuel action is mirrored into
Executive Actions and kept in step.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.equipment import Equipment
from app.models.executive_action import ExecutiveAction
from app.models.fuel import FuelAction, FuelAnomaly
from app.models.user import User
from app.services.fuel import anomaly_service, consumption
from app.services.fuel.common import as_utc, local_date, local_day_bounds, site_zone, user_name
from app.services.fuel.setup_service import get_settings, price_on
from app.services.module_license_service import CORE_MODULE, is_module_enabled

logger = logging.getLogger(__name__)

BEFORE_DAYS = 14
OPEN_STATUSES = ("assigned", "in_progress", "measuring")
EDITABLE_STATUSES = ("assigned", "in_progress", "cancelled")
EXECUTIVE_STATUS = {"assigned": "open", "in_progress": "in_progress", "measuring": "in_progress", "verified": "completed"}
SAVINGS_BY_KIND = {
    "lph_above_baseline": "fuel_rate",
    "delivery_difference": "one_off",
}


def _error(code: str, message: str, status_code: int = 422) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def _scoped(db: Session, tenant: dict):
    return db.query(FuelAction).filter(
        FuelAction.company_id == tenant["company_id"],
        FuelAction.mine_id == tenant["mine_id"],
    )


def _today(db: Session, tenant: dict, now: datetime) -> date:
    return local_date(now, site_zone(get_settings(db, tenant).timezone))


def _history(row: FuelAction, event: str, now: datetime, by: Optional[str] = None, **extra) -> None:
    entry = {"at": as_utc(now).isoformat(), "event": event}
    if by:
        entry["by"] = by
    for key, value in extra.items():
        entry[key] = value.isoformat() if isinstance(value, (date, datetime)) else value
    row.history = list(row.history or []) + [entry]


def _price(db: Session, tenant: dict, day: date) -> Optional[float]:
    price = price_on(db, tenant, day)
    return float(price.price_per_l) if price else None


def get_action(db: Session, tenant: dict, action_id: int) -> FuelAction:
    row = _scoped(db, tenant).filter(FuelAction.id == action_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Action not found")
    return row


# ------------------------------------------------------------
# Owners
# ------------------------------------------------------------

def _apply_owner(db: Session, row: FuelAction, data: dict, actor) -> None:
    """An owner is a user of the same company, or a typed name and team."""

    if "owner_user_id" in data:
        owner_id = data["owner_user_id"]
        if owner_id is not None:
            owner = db.query(User).filter(User.id == owner_id, User.company_id == getattr(actor, "company_id", None)).first()
            if owner is None or not owner.is_active:
                raise _error("owner_unknown", "That person was not found")
            row.owner_user_id = owner.id
            row.owner_name = owner.full_name or owner.email
        else:
            row.owner_user_id = None
    if data.get("owner_name") is not None and row.owner_user_id is None:
        row.owner_name = data["owner_name"].strip() or None
    if "owner_team" in data:
        row.owner_team = (data["owner_team"] or "").strip() or None


# ------------------------------------------------------------
# Expected savings (estimates until verified)
# ------------------------------------------------------------

def expected_from_anomaly(db: Session, tenant: dict, anomaly: FuelAnomaly, today: date) -> dict:
    kind = SAVINGS_BY_KIND.get(anomaly.kind, "none")
    out = {
        "savings_type": kind,
        "subject_type": anomaly.subject_type,
        "subject_id": anomaly.subject_id,
        "subject_code": anomaly.subject_code,
        "expected_litres_month": None,
        "expected_cost": None,
        "expected_period": None,
    }
    price = _price(db, tenant, today)
    ev = anomaly.evidence or {}
    params = anomaly.params or {}
    if kind == "fuel_rate":
        rate, baseline = params.get("rate"), params.get("baseline")
        hours = ev.get("hours_per_day")
        if rate and baseline and hours and rate > baseline:
            litres = round((rate - baseline) * hours * 30, 1)
            out.update(expected_litres_month=litres, expected_period="month",
                       expected_cost=round(litres * price) if price else None)
    elif kind == "one_off":
        if (params.get("difference") or 0) < 0:
            out.update(expected_period="one_off",
                       expected_cost=float(anomaly.est_cost) if anomaly.est_cost is not None else None)
        else:
            out["savings_type"] = "none"
    return out


# ------------------------------------------------------------
# Measurement (fuel_rate)
# ------------------------------------------------------------

def measure(db: Session, tenant: dict, row: FuelAction, now: datetime) -> Optional[dict]:
    """Before/after L/h for the action's unit, stored on the action."""

    if row.savings_type != "fuel_rate" or row.subject_type != "equipment" or not row.subject_id or not row.started_on:
        return row.measurement
    settings = get_settings(db, tenant)
    zone = site_zone(settings.timezone)
    today = local_date(now, zone)
    min_days = int(settings.savings_min_days_after or 7)

    unit = db.query(Equipment).filter(
        Equipment.id == row.subject_id,
        Equipment.company_id == tenant["company_id"],
        Equipment.mine_id == tenant["mine_id"],
    ).first()
    if unit is None:
        return row.measurement

    before_from = row.started_on - timedelta(days=BEFORE_DAYS)
    b_start = local_day_bounds(before_from, zone)[0]
    b_end = local_day_bounds(row.started_on, zone)[0]
    end = local_day_bounds(today, zone)[1]
    fills = consumption.load_fills(db, tenant, b_start, end, {unit.id: unit}, lookback_days=10).get(unit.id, [])
    before = consumption.unit_period(fills, b_start, b_end)

    after = None
    after_days = 0
    if row.done_on:
        a_start = local_day_bounds(row.done_on, zone)[0]
        after = consumption.unit_period(fills, a_start, end)
        after_days = len({local_date(f.at, zone) for f in fills if f.at >= a_start})

    ready = bool(after and after.rate is not None and before.rate is not None and after_days >= min_days)
    price = _price(db, tenant, today)
    litres = cost = monthly = None
    if ready:
        difference = before.rate - after.rate
        litres = round(max(0.0, difference) * (after.hours or 0), 1)
        cost = round(litres * price) if price else None
        span = max((today - row.done_on).days + 1, 1)
        if difference > 0 and price and after.hours:
            monthly = round(difference * (after.hours / span) * 30 * price)

    baseline, _source = consumption.unit_baseline(unit, {})
    row.measurement = {
        "before_from": before_from.isoformat(),
        "before_to": (row.started_on - timedelta(days=1)).isoformat(),
        "before_rate": before.rate,
        "before_hours": before.hours,
        "after_from": row.done_on.isoformat() if row.done_on else None,
        "after_rate": after.rate if after else None,
        "after_hours": after.hours if after else None,
        "after_days": after_days,
        "min_days": min_days,
        "ready": ready,
        "litres": litres,
        "cost": cost,
        "price": price,
        "monthly_cost_estimate": monthly,
        "baseline": baseline,
        "measured_on": today.isoformat(),
    }
    return row.measurement


# ------------------------------------------------------------
# Executive Actions mirror (when Core is licensed)
# ------------------------------------------------------------

def _mirror(db: Session, tenant: dict, row: FuelAction, severity: Optional[str] = None) -> None:
    try:
        if not is_module_enabled(db, tenant["company_id"], tenant["mine_id"], CORE_MODULE):
            return
        existing = None
        if row.executive_action_id:
            existing = db.query(ExecutiveAction).filter(
                ExecutiveAction.id == row.executive_action_id,
                ExecutiveAction.company_id == tenant["company_id"],
                ExecutiveAction.mine_id == tenant["mine_id"],
            ).first()
        if row.status == "cancelled":
            if existing is not None:
                db.delete(existing)
                row.executive_action_id = None
                db.commit()
            return

        if row.verified_cost is not None:
            benefit = f"Verified saving ₮{float(row.verified_cost):,.0f}"
        elif row.expected_cost is not None:
            period = " / month" if row.expected_period == "month" else ""
            benefit = f"Expected ₮{float(row.expected_cost):,.0f}{period} (estimate)"
        else:
            benefit = None
        owner = " · ".join(part for part in (row.owner_name, row.owner_team) if part) or None
        values = dict(
            kpi_key="fuel",
            kpi_name="Fuel Management",
            title=row.title[:500],
            description=row.description,
            priority={"high": "high", "low": "low"}.get(severity or "", "medium"),
            owner=owner,
            timing=row.due_date.isoformat() if row.due_date else None,
            expected_benefit=benefit,
            source="fuel",
            category="Fuel Management",
            status=EXECUTIVE_STATUS.get(row.status, "open"),
            due_date=row.due_date,
            completed_at=row.verified_at if row.status == "verified" else None,
        )
        if existing is None:
            existing = ExecutiveAction(
                company_id=tenant["company_id"],
                mine_id=tenant["mine_id"],
                action_key=f"fuel-action-{row.id}",
                **values,
            )
            db.add(existing)
            db.flush()
            row.executive_action_id = existing.id
        else:
            if severity is None:
                values.pop("priority")  # keep the priority set from the source case
            for key, value in values.items():
                setattr(existing, key, value)
        db.commit()
    except Exception:  # the Core mirror must never block fuel work
        db.rollback()
        logger.exception("Mirroring fuel action %s into Executive Actions failed", row.id)


# ------------------------------------------------------------
# Create, edit, mark done, verify
# ------------------------------------------------------------

def create_action(db: Session, tenant: dict, data, user, now: datetime) -> FuelAction:
    today = _today(db, tenant, now)
    values = data.model_dump(exclude_unset=True)
    anomaly = None
    defaults: dict = {}
    if values.get("anomaly_id"):
        anomaly = anomaly_service.get_anomaly(db, tenant, values["anomaly_id"], user)
        defaults = expected_from_anomaly(db, tenant, anomaly, today)

    row = FuelAction(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        title=values["title"].strip(),
        description=(values.get("description") or "").strip() or None,
        anomaly_id=anomaly.id if anomaly else None,
        subject_type=defaults.get("subject_type", "none"),
        subject_id=defaults.get("subject_id"),
        subject_code=defaults.get("subject_code"),
        status="assigned",
        savings_type=values.get("savings_type") or defaults.get("savings_type", "none"),
        expected_litres_month=defaults.get("expected_litres_month"),
        expected_cost=defaults.get("expected_cost"),
        expected_period=defaults.get("expected_period"),
        started_on=values.get("started_on") or today,
        due_date=values.get("due_date"),
        created_by_id=getattr(user, "id", None),
        created_by_name=user_name(user),
        history=[],
    )
    if values.get("equipment_id"):
        unit = db.query(Equipment).filter(
            Equipment.id == values["equipment_id"],
            Equipment.company_id == tenant["company_id"],
            Equipment.mine_id == tenant["mine_id"],
        ).first()
        if unit is None:
            raise _error("equipment_unknown", "That machine was not found")
        row.subject_type, row.subject_id, row.subject_code = "equipment", unit.id, unit.code
    for key in ("expected_cost", "expected_litres_month"):
        if values.get(key) is not None:
            setattr(row, key, values[key])
    if values.get("expected_cost") is not None and not row.expected_period:
        row.expected_period = "one_off" if row.savings_type == "one_off" else "month"
    if row.savings_type == "fuel_rate" and row.subject_type != "equipment":
        raise _error("savings_needs_equipment", "A fuel-per-hour saving needs a machine")
    if row.started_on > today or (row.due_date and row.due_date < row.started_on - timedelta(days=365)):
        raise _error("date_invalid", "Check the dates")

    _apply_owner(db, row, values, user)
    _history(row, "created", now, by=user_name(user))
    db.add(row)
    db.flush()
    measure(db, tenant, row, now)  # the "before" figure is known from the start
    db.commit()
    db.refresh(row)

    if anomaly is not None and anomaly.status == "open":
        anomaly_service.start_investigation(db, tenant, anomaly.id, user, now)
    _mirror(db, tenant, row, anomaly.severity if anomaly else None)
    db.refresh(row)
    return row


def update_action(db: Session, tenant: dict, action_id: int, data, user, now: datetime) -> FuelAction:
    row = get_action(db, tenant, action_id)
    today = _today(db, tenant, now)
    values = data.model_dump(exclude_unset=True)
    if row.status in ("verified", "cancelled") and set(values) - {"note"}:
        raise _error("action_closed", "This action is already closed", 409)

    for key in ("title", "description", "note"):
        if key in values:
            text = (values[key] or "").strip()
            if key == "title" and not text:
                raise _error("title_required", "Give the action a title")
            setattr(row, key, text or None)
    for key in ("due_date", "started_on", "expected_cost", "expected_litres_month"):
        if key in values:
            setattr(row, key, values[key])
    if "savings_type" in values:
        if values["savings_type"] == "fuel_rate" and row.subject_type != "equipment":
            raise _error("savings_needs_equipment", "A fuel-per-hour saving needs a machine")
        row.savings_type = values["savings_type"]
    if row.started_on and row.started_on > today:
        raise _error("date_invalid", "The start date can't be in the future")
    _apply_owner(db, row, values, user)

    if "done_on" in values:
        done = values["done_on"]
        if done is None:
            row.done_on = None
            if row.status == "measuring":
                row.status = "in_progress"
                _history(row, "reopened", now, by=user_name(user))
        else:
            if done > today or (row.started_on and done < row.started_on):
                raise _error("date_invalid", "The done date must be between the start date and today")
            row.done_on = done
            row.status = "measuring"
            _history(row, "done", now, by=user_name(user), done_on=done)

    if "status" in values and values["status"] != row.status:
        new = values["status"]
        if new not in EDITABLE_STATUSES:
            raise _error("status_invalid", "Use Mark done or Verify for that step")
        if new != "cancelled" and row.status == "measuring":
            row.done_on = None
        row.status = new
        _history(row, new, now, by=user_name(user))

    measure(db, tenant, row, now)
    db.commit()
    db.refresh(row)
    _mirror(db, tenant, row)
    db.refresh(row)
    return row


def verify(db: Session, tenant: dict, action_id: int, data, user, now: datetime) -> FuelAction:
    row = get_action(db, tenant, action_id)
    if row.status != "measuring":
        raise _error("action_not_done", "Mark the action done first")
    note = (data.note or "").strip() or None
    if row.savings_type == "fuel_rate":
        m = measure(db, tenant, row, now) or {}
        if not m.get("ready"):
            raise _error("measurement_not_ready", f"Needs {m.get('min_days', 7)} days of fills after the work")
        row.verified_litres = m.get("litres") or 0
        row.verified_cost = m.get("cost") or 0
    elif row.savings_type == "one_off":
        if data.amount is None or data.amount < 0:
            raise _error("amount_required", "Enter the amount recovered")
        row.verified_litres = None
        row.verified_cost = round(data.amount)
    else:
        row.verified_litres = None
        row.verified_cost = 0
    row.status = "verified"
    row.verified_by_id = getattr(user, "id", None)
    row.verified_by_name = user_name(user)
    row.verified_at = now
    if note:
        row.note = note
    _history(row, "verified", now, by=user_name(user), cost=float(row.verified_cost or 0))
    db.commit()
    db.refresh(row)
    _mirror(db, tenant, row)
    db.refresh(row)
    return row


# ------------------------------------------------------------
# Reading
# ------------------------------------------------------------

def is_overdue(row: FuelAction, today: date) -> bool:
    return bool(row.due_date and row.due_date < today and row.status in ("assigned", "in_progress"))


def list_actions(db: Session, tenant: dict, include_cancelled: bool = False) -> list[FuelAction]:
    query = _scoped(db, tenant)
    if not include_cancelled:
        query = query.filter(FuelAction.status != "cancelled")
    return query.order_by(FuelAction.due_date.is_(None), FuelAction.due_date, FuelAction.id).all()


def verified_in(db: Session, tenant: dict, first: date, last: date, rows: bool = True) -> dict:
    """Actions verified in [first, last] (site days): count, ₮ and litres."""
    zone = site_zone(get_settings(db, tenant).timezone)
    start, end = local_day_bounds(first, zone)[0], local_day_bounds(last, zone)[1]
    found = (
        db.query(FuelAction)
        .filter(
            FuelAction.company_id == tenant["company_id"],
            FuelAction.mine_id == tenant["mine_id"],
            FuelAction.status == "verified",
            FuelAction.verified_at >= start,
            FuelAction.verified_at < end,
        )
        .all()
    )
    out = {
        "count": len(found),
        "cost": round(sum(float(r.verified_cost or 0) for r in found)),
        "litres": round(sum(float(r.verified_litres or 0) for r in found), 1),
    }
    if rows:
        out["rows"] = found
    return out


def for_anomaly(db: Session, tenant: dict, anomaly_id: int) -> list[FuelAction]:
    return _scoped(db, tenant).filter(FuelAction.anomaly_id == anomaly_id, FuelAction.status != "cancelled").all()


def summary(db: Session, tenant: dict, now: datetime, rows: Optional[list[FuelAction]] = None) -> dict:
    zone = site_zone(get_settings(db, tenant).timezone)
    today = local_date(now, zone)
    month_start = today.replace(day=1)
    rows = rows if rows is not None else list_actions(db, tenant)
    open_rows = [r for r in rows if r.status in OPEN_STATUSES]
    overdue = sorted((r for r in rows if is_overdue(r, today)), key=lambda r: r.due_date)
    verified = [
        r for r in rows
        if r.status == "verified" and r.verified_at and local_date(as_utc(r.verified_at), zone) >= month_start
    ]
    upcoming = sorted((r for r in open_rows if r.due_date), key=lambda r: r.due_date)
    expected_month = sum(float(r.expected_cost) for r in open_rows if r.expected_cost is not None and r.expected_period == "month")
    expected_once = sum(float(r.expected_cost) for r in open_rows if r.expected_cost is not None and r.expected_period == "one_off")
    return {
        "open": len(open_rows),
        "from_cases": len({r.anomaly_id for r in open_rows if r.anomaly_id}),
        "overdue": len(overdue),
        "first_overdue": serialize(overdue[0], today) if overdue else None,
        "verified_count": len(verified),
        "verified_cost": round(sum(float(r.verified_cost or 0) for r in verified)),
        "verified_litres": round(sum(float(r.verified_litres or 0) for r in verified), 1),
        "expected_month": round(expected_month),
        "expected_one_off": round(expected_once),
        "next_due": serialize(upcoming[0], today) if upcoming else None,
    }


def serialize(row: FuelAction, today: date) -> dict:
    return {
        "id": row.id,
        "title": row.title,
        "description": row.description,
        "anomaly_id": row.anomaly_id,
        "subject_type": row.subject_type,
        "subject_id": row.subject_id,
        "subject_code": row.subject_code,
        "owner_user_id": row.owner_user_id,
        "owner_name": row.owner_name,
        "owner_team": row.owner_team,
        "due_date": row.due_date,
        "overdue": is_overdue(row, today),
        "status": row.status,
        "savings_type": row.savings_type,
        "expected_litres_month": float(row.expected_litres_month) if row.expected_litres_month is not None else None,
        "expected_cost": float(row.expected_cost) if row.expected_cost is not None else None,
        "expected_period": row.expected_period,
        "started_on": row.started_on,
        "done_on": row.done_on,
        "measurement": row.measurement,
        "verified_litres": float(row.verified_litres) if row.verified_litres is not None else None,
        "verified_cost": float(row.verified_cost) if row.verified_cost is not None else None,
        "verified_by_name": row.verified_by_name,
        "verified_at": as_utc(row.verified_at) if row.verified_at else None,
        "note": row.note,
        "executive_action_id": row.executive_action_id,
        "created_by_name": row.created_by_name,
        "created_at": as_utc(row.created_at) if row.created_at else None,
    }


def detail(db: Session, tenant: dict, row: FuelAction, now: datetime, user) -> dict:
    today = _today(db, tenant, now)
    if row.status in OPEN_STATUSES and row.savings_type == "fuel_rate":
        measure(db, tenant, row, now)
        db.commit()
    out = serialize(row, today)
    out["history"] = row.history or []
    out["anomaly"] = None
    if row.anomaly_id:
        try:  # a restricted case stays hidden from those who can't see it
            out["anomaly"] = anomaly_service.serialize(anomaly_service.get_anomaly(db, tenant, row.anomaly_id, user))
        except HTTPException:
            out["anomaly"] = None
    return out
