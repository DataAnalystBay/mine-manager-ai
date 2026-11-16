"""
Shift instances: a shift pattern on a date, with its crew and status.

Shift times and crews come from Setup, so 12-hour day and night shifts
are only the default (open question D4).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import status
from sqlalchemy.orm import Session

from app.models.dispatch import DispatchCrew, DispatchSettings, DispatchShiftPattern
from app.models.dispatch_records import DispatchShift
from app.services.dispatch import rules
from app.services.dispatch.common import as_utc, error, insert_missing, iso, local_date, scope, site_zone
from app.services.dispatch.defaults import ensure_settings


def zone_for(db: Session, tenant: dict):
    return site_zone(ensure_settings(db, tenant).timezone)


def _active_patterns(db: Session, tenant: dict) -> list[DispatchShiftPattern]:
    return (
        db.query(DispatchShiftPattern)
        .filter_by(**scope(tenant), is_active=True)
        .order_by(DispatchShiftPattern.sort, DispatchShiftPattern.id)
        .all()
    )


def crew_for(
    db: Session,
    tenant: dict,
    settings: DispatchSettings,
    pattern: DispatchShiftPattern,
    shift_date: date,
) -> Optional[int]:
    """
    The crew on a shift by rotation: crews take turns on each pattern,
    swapping every `crew_rotation_days`. Without an anchor date the
    supervisor picks the crew.
    """

    if settings.crew_rotation_anchor is None:
        return None
    crews = (
        db.query(DispatchCrew)
        .filter_by(**scope(tenant), is_active=True)
        .order_by(DispatchCrew.code)
        .all()
    )
    if not crews:
        return None
    patterns = [p.id for p in _active_patterns(db, tenant)]
    position = patterns.index(pattern.id) if pattern.id in patterns else 0
    period = (shift_date - settings.crew_rotation_anchor).days // settings.crew_rotation_days
    return crews[(position + period) % len(crews)].id


def ensure_shift(
    db: Session,
    tenant: dict,
    pattern_id: int,
    shift_date: date,
    crew_id: Optional[int] = None,
) -> DispatchShift:
    """The shift for a pattern and date, created on first use."""

    row = db.query(DispatchShift).filter_by(**scope(tenant), pattern_id=pattern_id, shift_date=shift_date).first()
    if row is not None:
        return row

    pattern = db.query(DispatchShiftPattern).filter_by(**scope(tenant), id=pattern_id).first()
    if pattern is None:
        raise error("not_found", "Shift pattern not found", status.HTTP_404_NOT_FOUND)
    if crew_id is not None and db.query(DispatchCrew.id).filter_by(**scope(tenant), id=crew_id).first() is None:
        raise error("not_found", "Crew not found", status.HTTP_404_NOT_FOUND)

    settings = ensure_settings(db, tenant)
    starts_at, ends_at = rules.shift_window(shift_date, pattern.start_time, pattern.end_time, site_zone(settings.timezone))
    # Phones syncing as a shift starts may all create it at once: whoever
    # loses the race uses the shift the winner made.
    insert_missing(
        db,
        DispatchShift,
        dict(
            **scope(tenant),
            pattern_id=pattern.id,
            crew_id=crew_id if crew_id is not None else crew_for(db, tenant, settings, pattern, shift_date),
            shift_date=shift_date,
            starts_at=starts_at,
            ends_at=ends_at,
            status="planned",
        ),
        ["company_id", "mine_id", "pattern_id", "shift_date"],
    )
    return db.query(DispatchShift).filter_by(**scope(tenant), pattern_id=pattern.id, shift_date=shift_date).one()


def shift_at(db: Session, tenant: dict, moment: datetime) -> DispatchShift:
    """The shift covering a moment, created if the patterns cover it."""

    moment = as_utc(moment)
    row = (
        db.query(DispatchShift)
        .filter_by(**scope(tenant))
        .filter(DispatchShift.starts_at <= moment, DispatchShift.ends_at > moment)
        .first()
    )
    if row is not None:
        return row

    zone = zone_for(db, tenant)
    today = local_date(moment, zone)
    patterns = _active_patterns(db, tenant)
    for day in (today - timedelta(days=1), today):
        for pattern in patterns:
            start, end = rules.shift_window(day, pattern.start_time, pattern.end_time, zone)
            if start <= moment < end:
                return ensure_shift(db, tenant, pattern.id, day)
    raise error("no_shift", "No shift pattern covers this time. Check the shifts in Setup.")


def get_shift(db: Session, tenant: dict, shift_id: int) -> DispatchShift:
    row = db.query(DispatchShift).filter_by(**scope(tenant), id=shift_id).first()
    if row is None:
        raise error("not_found", "Shift not found", status.HTTP_404_NOT_FOUND)
    return row


def refresh_status(row: DispatchShift, now: datetime) -> DispatchShift:
    """Move a shift along by the clock. An approved shift stays approved."""

    now = as_utc(now)
    if row.status == "planned" and now >= as_utc(row.starts_at):
        row.status = "active"
    if row.status == "active" and now >= as_utc(row.ends_at):
        row.status = "closed"
    return row


def nearby(db: Session, tenant: dict, now: datetime, before: int = 2, after: int = 2) -> list[DispatchShift]:
    """
    The shift running now with the ones just before and after it, for
    the shift pickers on 03, 04 and 05 (a supervisor plans the next one).
    Created on first use, like the current shift.
    """

    now = as_utc(now)
    zone = zone_for(db, tenant)
    today = local_date(now, zone)
    patterns = _active_patterns(db, tenant)
    windows = []
    for offset in range(-3, 4):
        day = today + timedelta(days=offset)
        for pattern in patterns:
            start, end = rules.shift_window(day, pattern.start_time, pattern.end_time, zone)
            windows.append((start, end, pattern.id, day))
    if not windows:
        raise error("no_shift", "No shift pattern covers this time. Check the shifts in Setup.")
    windows.sort(key=lambda w: (w[0], w[2]))
    current = next((i for i, w in enumerate(windows) if w[0] <= now < w[1]), None)
    if current is None:  # between shifts: the next one to start
        current = next((i for i, w in enumerate(windows) if w[0] > now), len(windows) - 1)
    picked = windows[max(current - before, 0): current + after + 1]
    return [ensure_shift(db, tenant, pattern_id, day) for _start, _end, pattern_id, day in picked]


def list_shifts(db: Session, tenant: dict, on_date: Optional[date] = None, limit: int = 60) -> list[DispatchShift]:
    query = db.query(DispatchShift).filter_by(**scope(tenant))
    if on_date is not None:
        query = query.filter(DispatchShift.shift_date == on_date)
    return query.order_by(DispatchShift.starts_at.desc()).limit(limit).all()


def serialize(db: Session, tenant: dict, row: DispatchShift) -> dict:
    pattern = db.query(DispatchShiftPattern).filter_by(**scope(tenant), id=row.pattern_id).first()
    crew = db.query(DispatchCrew).filter_by(**scope(tenant), id=row.crew_id).first() if row.crew_id else None
    return {
        "id": row.id,
        "pattern_id": row.pattern_id,
        "pattern_code": pattern.code if pattern else None,
        "pattern_name": pattern.name if pattern else None,
        "pattern_name_en": pattern.name_en if pattern else None,
        "crew_id": row.crew_id,
        "crew_name": crew.name if crew else None,
        "shift_date": row.shift_date.isoformat(),
        "starts_at": iso(row.starts_at),
        "ends_at": iso(row.ends_at),
        "status": row.status,
        "supervisor_name": row.supervisor_name,
        "dispatcher_name": row.dispatcher_name,
    }
