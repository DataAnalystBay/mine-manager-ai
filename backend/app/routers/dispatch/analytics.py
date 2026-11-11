"""
Mine Dispatch Phase D5: 01 Overview, 06 Productivity, the 02 live board
(read-only lanes, decision T7) and the shift event feed. All read only;
moving a truck from the live board uses the D2 assignment endpoints.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import require_dispatch_reader
from app.database import get_db
from app.models.dispatch_records import DispatchShift
from app.models.user import User
from app.services.dispatch import alert_service, analytics_service, shift_service
from app.services.dispatch.common import as_utc, error, local_date, scope, utc_now
from app.services.module_license_service import require_module

dispatch_tenant = require_module("dispatch")

router = APIRouter(prefix="/api/dispatch", tags=["Mine Dispatch · Analysis"])

# Longest period the productivity page reads at once.
MAX_RANGE_DAYS = 62
# Shifts before the period used for the "compared with" figures.
BASELINE_SHIFTS = 14


def _shift_or_current(db: Session, tenant: dict, shift_id: Optional[int]):
    now = utc_now()
    row = shift_service.get_shift(db, tenant, shift_id) if shift_id else shift_service.shift_at(db, tenant, now)
    shift_service.refresh_status(row, now)
    return row, now


@router.get("/overview")
def read_overview(
    shift_id: Optional[int] = Query(None),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    shift, now = _shift_or_current(db, tenant, shift_id)
    db.commit()
    alert_service.evaluate_quietly(db, tenant, now)
    return analytics_service.overview(db, tenant, shift, now)


@router.get("/productivity")
def read_productivity(
    shift_id: Optional[int] = Query(None),
    date_from: Optional[date] = Query(None, alias="from"),
    date_to: Optional[date] = Query(None, alias="to"),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    now = utc_now()
    if shift_id:
        shifts = [shift_service.get_shift(db, tenant, shift_id)]
    else:
        today = local_date(now, shift_service.zone_for(db, tenant))
        last = date_to or today
        first = date_from or last - timedelta(days=6)
        if first > last:
            raise error("range_invalid", "The start date is after the end date")
        if (last - first).days >= MAX_RANGE_DAYS:
            raise error("range_too_long", f"Choose at most {MAX_RANGE_DAYS} days")
        shifts = analytics_service.shifts_between(db, tenant, first, last)
    data = analytics_service.productivity(db, tenant, shifts, now)
    started = [s for s in shifts if as_utc(s.starts_at) < as_utc(now)]
    baseline_rows = []
    if started:
        baseline_rows = (
            db.query(DispatchShift)
            .filter_by(**scope(tenant))
            .filter(DispatchShift.starts_at < started[0].starts_at)
            .order_by(DispatchShift.starts_at.desc())
            .limit(BASELINE_SHIFTS)
            .all()
        )
    baseline = analytics_service._fleet(db, tenant, baseline_rows, now) if baseline_rows else None
    if baseline is not None and not baseline["trips"]:
        baseline = None  # earlier shifts with nothing recorded are no basis for comparison
    db.rollback()  # reading only; nothing here is saved
    return {
        **data,
        "from": started[0].shift_date.isoformat() if started else None,
        "to": started[-1].shift_date.isoformat() if started else None,
        "baseline": {**baseline, "shifts": len(baseline_rows)} if baseline else None,
    }


@router.get("/shifts/{shift_id}/live")
def read_live(
    shift_id: int,
    after: Optional[datetime] = Query(None),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    """Polled every 15 s by board 02. `after` is the previous event cursor."""

    shift, now = _shift_or_current(db, tenant, shift_id)
    db.commit()
    alert_service.evaluate_quietly(db, tenant, now)
    return analytics_service.live(db, tenant, shift, now, after)


@router.get("/shifts/{shift_id}/events")
def read_events(
    shift_id: int,
    after: Optional[datetime] = Query(None),
    tenant: dict = Depends(dispatch_tenant),
    db: Session = Depends(get_db),
    _: User = Depends(require_dispatch_reader),
):
    shift = shift_service.get_shift(db, tenant, shift_id)
    return analytics_service.events(db, tenant, shift, after)
