"""
Engine hours from telematics (Wialon or the open feed), set next to the
hour meter typed at fills.

A fill is paired with the telematics reading nearest to it (within an
hour). Between two paired fills the meter should have moved about as
much as the engine-hours counter; more than MISMATCH_PCT apart over at
least MIN_HOURS means one of the two is wrong.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.models.fuel import FuelTelematicsReading
from app.services.fuel.common import as_utc

NEAR = timedelta(minutes=60)
MISMATCH_PCT = 10.0
MIN_HOURS = 10.0

Readings = list[tuple[datetime, float]]


def load_hours(db: Session, tenant: dict, start: datetime, end: datetime) -> dict[int, Readings]:
    rows = (
        db.query(FuelTelematicsReading.equipment_id, FuelTelematicsReading.at, FuelTelematicsReading.engine_hours)
        .filter(
            FuelTelematicsReading.company_id == tenant["company_id"],
            FuelTelematicsReading.mine_id == tenant["mine_id"],
            FuelTelematicsReading.engine_hours.isnot(None),
            FuelTelematicsReading.at >= start - NEAR,
            FuelTelematicsReading.at < end + NEAR,
        )
        .order_by(FuelTelematicsReading.equipment_id, FuelTelematicsReading.at)
        .all()
    )
    out: dict[int, Readings] = {}
    for equipment_id, at, hours in rows:
        out.setdefault(equipment_id, []).append((as_utc(at), float(hours)))
    return out


def nearest(readings: Readings, at: Optional[datetime]) -> Optional[float]:
    if not readings or at is None:
        return None
    moment = as_utc(at)
    best = min(readings, key=lambda r: abs(r[0] - moment))
    return best[1] if abs(best[0] - moment) <= NEAR else None


def between(readings: Readings, start_at: Optional[datetime], end_at: Optional[datetime]) -> Optional[float]:
    """Engine hours run between two moments (both need a reading nearby)."""

    first, last = nearest(readings, start_at), nearest(readings, end_at)
    if first is None or last is None or last < first:
        return None
    return round(last - first, 1)


def compare(fills: list, readings: Readings) -> Optional[dict]:
    """Meter travel vs engine hours for fills (ordered, with .at and
    .meter). None when there is too little to compare."""

    paired = [(f, h) for f in fills if f.meter is not None and (h := nearest(readings, f.at)) is not None]
    if len(paired) < 2:
        return None
    (first, first_h), (last, last_h) = paired[0], paired[-1]
    engine = last_h - first_h
    if engine < MIN_HOURS:
        return None
    meter = float(last.meter) - float(first.meter)
    diff_pct = (meter - engine) / engine * 100
    return {
        "meter_hours": round(meter, 1),
        "telematics_hours": round(engine, 1),
        "diff_pct": round(diff_pct, 1),
        "fills": len(paired),
        "from": as_utc(first.at),
        "to": as_utc(last.at),
        "mismatch": abs(diff_pct) > MISMATCH_PCT,
    }
