"""
First day at a new site (Target Design v1, board 03): six setup steps,
worked out from what the site already has.

    1 sources      every switched-on module has its sources (automatic)
    2 master_data  every active unit has the fields the checks need
    3 owners       every expected source has an owner
    4 history      past months imported (optional: "start without history")
    5 alerts       the late-report email is on for owners with an account
    6 first_week   look at Data health together, 7 days after the start

A manager can mark steps 2-6 done by hand; only those marks are stored.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.models.data_management import DataSetupStep
from app.services.data import datasets as ds_mod
from app.services.data import health_service as health
from app.services.data.common import SITE_ZONE, as_utc, error, iso, site_today, user_name

STEPS = ("sources", "master_data", "owners", "history", "alerts", "first_week")
MARKABLE = frozenset(STEPS[1:])
FIRST_WEEK_DAYS = 7


def _scope(tenant: dict) -> dict:
    return {"company_id": int(tenant["company_id"]), "mine_id": int(tenant["mine_id"])}


def _started(rows, now: datetime) -> date:
    """The day Data Management was switched on: when its first source was made."""

    times = [as_utc(r.created_at) for r in rows if isinstance(r.created_at, datetime)]
    return min(times).astimezone(SITE_ZONE).date() if times else site_today(now)


def _history_from(db: Session, tenant: dict, modules: dict) -> Optional[date]:
    days = []
    for ds in ds_mod.enabled(modules):
        try:
            first = ds_mod.first_day(db, tenant, ds)
        except Exception:  # a module whose tables are not there yet
            db.rollback()
            continue
        if first:
            days.append(first)
    return min(days) if days else None


def setup(db: Session, tenant: dict, modules: dict, now: datetime) -> dict:
    rows = health.ensure_sources(db, tenant, modules)
    started = _started(rows, now)
    marks = {m.step: m for m in db.query(DataSetupStep).filter_by(**_scope(tenant)).all()}

    expected = [r for r in rows if r.expected != "none"]
    owned = [r for r in expected if r.owner_user_id or r.owner_name]
    with_account = [r for r in rows if r.owner_user_id]
    alerts_on = [r for r in with_account if r.alert_enabled is not False]
    equipment = health.master_data(db, tenant, modules)["equipment"]
    history_from = _history_from(db, tenant, modules)
    week = started + timedelta(days=FIRST_WEEK_DAYS)

    facts = {
        "sources": {"count": len(rows), "modules": sorted({health.SOURCES[r.key][0] for r in rows})},
        "master_data": {"active": equipment["active"], "complete": equipment["complete"]},
        "owners": {"owned": len(owned), "total": len(expected)},
        "history": {"first_day": iso(history_from)},
        "alerts": {"on": len(alerts_on), "with_account": len(with_account)},
        "first_week": {"due": week.isoformat(), "due_passed": site_today(now) >= week},
    }
    automatic = {
        "sources": bool(rows),
        "master_data": equipment["active"] > 0 and equipment["complete"] == equipment["active"],
        "owners": bool(expected) and len(owned) == len(expected),
        "history": history_from is not None and history_from < started,
        "alerts": bool(with_account) and len(alerts_on) == len(with_account),
        "first_week": False,
    }
    steps = []
    for n, key in enumerate(STEPS, start=1):
        mark = marks.get(key)
        steps.append({
            "n": n,
            "key": key,
            "done": automatic[key] or mark is not None,
            "automatic": automatic[key],
            "marked_by": mark.done_by_name if mark else None,
            "marked_at": iso(as_utc(mark.done_at)) if mark and mark.done_at else None,
            "markable": key in MARKABLE,
            "facts": facts[key],
        })
    done = sum(1 for s in steps if s["done"])
    return {"started": started.isoformat(), "done": done, "total": len(STEPS), "complete": done == len(STEPS), "steps": steps}


def mark(db: Session, tenant: dict, step: str, done: bool, user) -> None:
    if step not in MARKABLE:
        raise error("setup_step_unknown", "This step cannot be marked by hand", 404)
    row = db.query(DataSetupStep).filter_by(**_scope(tenant), step=step).first()
    if done and row is None:
        db.add(DataSetupStep(**_scope(tenant), step=step, done_by_name=user_name(user)))
    elif not done and row is not None:
        db.delete(row)
    db.commit()
