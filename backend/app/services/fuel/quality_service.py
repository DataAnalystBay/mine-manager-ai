"""Data quality for a month (Target Design board 07, lower half)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace

from sqlalchemy.orm import Session

from app.models.equipment import Equipment
from app.models.fuel import FuelTankDip, FuelTransaction
from app.services.fuel import telematics
from app.services.fuel import validation as rules
from app.services.fuel.common import as_utc, local_date, local_day_bounds, site_zone
from app.services.fuel.setup_service import get_settings, list_tanks


def month_quality(db: Session, tenant: dict, month: date, now: datetime) -> dict:
    zone = site_zone(get_settings(db, tenant).timezone)
    first = month.replace(day=1)
    next_month = (first + timedelta(days=32)).replace(day=1)
    today = local_date(now, zone)
    last = min(next_month - timedelta(days=1), today)
    start = local_day_bounds(first, zone)[0]
    end = local_day_bounds(last, zone)[1] if last >= first else start

    rows = (
        db.query(FuelTransaction)
        .filter(
            FuelTransaction.company_id == tenant["company_id"],
            FuelTransaction.mine_id == tenant["mine_id"],
            FuelTransaction.status != "void",
            FuelTransaction.occurred_at >= start,
            FuelTransaction.occurred_at < end,
        )
        .all()
    )

    flag_counts = {flag: 0 for flag in rules.ALL_FLAGS}
    passing = 0
    for row in rows:
        flags = list(row.flags or [])
        if not flags:
            passing += 1
        for flag in flags:
            flag_counts[flag] = flag_counts.get(flag, 0) + 1

    # Tank-days with no dip at all (missing is not zero: it is reported).
    missing_dips = []
    days = (last - first).days + 1 if last >= first else 0
    for tank in list_tanks(db, tenant, active_only=True):
        dipped = {
            local_date(as_utc(d.measured_at), zone)
            for d in db.query(FuelTankDip).filter(
                FuelTankDip.company_id == tenant["company_id"],
                FuelTankDip.mine_id == tenant["mine_id"],
                FuelTankDip.tank_id == tank.id,
                FuelTankDip.is_void.is_(False),
                FuelTankDip.measured_at >= start,
                FuelTankDip.measured_at < end,
            )
        }
        missing = [first + timedelta(days=i) for i in range(days) if first + timedelta(days=i) not in dipped]
        if missing:
            missing_dips.append({"tank_id": tank.id, "tank_code": tank.code, "days": len(missing)})

    return {
        "telematics": _telematics(db, tenant, rows, start, end),
        "month": first.isoformat()[:7],
        "records": len(rows),
        "passing": passing,
        "passing_pct": round(passing / len(rows) * 100, 1) if rows else None,
        "needs_review": sum(1 for row in rows if row.status == "needs_review"),
        "flags": flag_counts,
        "missing_dips": missing_dips,
        "missing_dip_days": sum(item["days"] for item in missing_dips),
    }


def _telematics(db: Session, tenant: dict, rows: list[FuelTransaction], start: datetime, end: datetime) -> dict:
    """Hour meter at fills vs the telematics engine-hours counter."""

    readings = telematics.load_hours(db, tenant, start, end)
    if not readings:
        return {"units_with_data": 0, "units_compared": 0, "mismatch": []}
    units = {
        u.id: u for u in db.query(Equipment).filter(
            Equipment.company_id == tenant["company_id"], Equipment.mine_id == tenant["mine_id"], Equipment.id.in_(list(readings))
        )
    }
    fills: dict[int, list] = {}
    for row in sorted(rows, key=lambda r: r.occurred_at):
        unit = units.get(row.equipment_id)
        if row.txn_type == "fill" and row.hour_meter is not None and unit is not None and unit.usage_meter != "km":
            fills.setdefault(row.equipment_id, []).append(SimpleNamespace(at=row.occurred_at, meter=float(row.hour_meter)))
    compared, mismatch = 0, []
    for equipment_id, unit_fills in fills.items():
        result = telematics.compare(unit_fills, readings[equipment_id])
        if result is None:
            continue
        compared += 1
        if result["mismatch"]:
            mismatch.append({
                "equipment_id": equipment_id,
                "code": units[equipment_id].code,
                "meter_hours": result["meter_hours"],
                "telematics_hours": result["telematics_hours"],
                "diff_pct": result["diff_pct"],
            })
    mismatch.sort(key=lambda m: -abs(m["diff_pct"]))
    return {"units_with_data": len(readings), "units_compared": compared, "mismatch": mismatch}
