"""
Reference cycle per route (decision T8): a route's cycle without queue,
computed from the load log, never stored (T8/T13).

Which cycles count: load-to-load cycles on the route that are not voided,
have no delay inside (T14) and are not flagged as outside the route's
cycle limits (cycle_below_min / cycle_above_max). Plan lines carry no
truck model, so cycles are matched by route only.

Which value is used, in this order:
1. "history": the median over the 14 shifts up to and including the
   one looked at, once they hold at least HISTORY_MIN_CYCLES (10) cycles;
2. "shift": this shift's own median, once it holds at least
   SHIFT_MIN_CYCLES (5) cycles;
3. "route_min": the route's set minimum, not measured. It is the fastest
   likely cycle, so anything worked out from it is a best case.

The window is counted back from the shift being looked at, so a past
shift or its report keeps its answer. One query per shift, or three for
a whole period through prefetch().
"""

from __future__ import annotations

from statistics import median
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dispatch import DispatchRoute
from app.models.dispatch_records import DispatchShift, DispatchTrip
from app.services.dispatch import rules
from app.services.dispatch.common import scope

REFERENCE_SHIFTS = 14
HISTORY_MIN_CYCLES = 10
SHIFT_MIN_CYCLES = rules.MIN_REFERENCE_CYCLES  # 5

SOURCE_HISTORY = "history"
SOURCE_SHIFT = "shift"
SOURCE_ROUTE_MIN = "route_min"

_OUTLIER_FLAGS = {rules.FLAG_CYCLE_BELOW_MIN, rules.FLAG_CYCLE_ABOVE_MAX}


def _cycle_rows(db: Session, tenant: dict, shift_ids):
    """(route_id, shift_id, cycle_min, flags) of the clean-cycle candidates in some shifts."""

    return (
        db.query(DispatchTrip.route_id, DispatchTrip.shift_id, DispatchTrip.cycle_min, DispatchTrip.flags)
        .filter_by(**scope(tenant))
        .filter(
            DispatchTrip.shift_id.in_(shift_ids),
            DispatchTrip.status != "void",
            DispatchTrip.route_id.isnot(None),
            DispatchTrip.cycle_min.isnot(None),
            DispatchTrip.cycle_spans_delay.is_(False),
        )
        .all()
    )


def prefetch(db: Session, tenant: dict, shifts: list[DispatchShift]) -> dict[int, list]:
    """Each shift's window rows, for many shifts in three queries (productivity reads a whole period)."""

    if not shifts:
        return {}
    first = min(s.starts_at for s in shifts)
    last = max(s.starts_at for s in shifts)
    inside = (
        db.query(DispatchShift.id, DispatchShift.starts_at).filter_by(**scope(tenant))
        .filter(DispatchShift.starts_at >= first, DispatchShift.starts_at <= last).all()
    )
    before = (
        db.query(DispatchShift.id, DispatchShift.starts_at).filter_by(**scope(tenant))
        .filter(DispatchShift.starts_at < first)
        .order_by(DispatchShift.starts_at.desc()).limit(REFERENCE_SHIFTS - 1).all()
    )
    ordered = sorted(inside + before, key=lambda row: row.starts_at)
    by_shift: dict[int, list] = {}
    for row in _cycle_rows(db, tenant, [row.id for row in ordered]):
        by_shift.setdefault(row.shift_id, []).append(row)
    out = {}
    for shift in shifts:
        upto = [row.id for row in ordered if row.starts_at <= shift.starts_at][-REFERENCE_SHIFTS:]
        out[shift.id] = [r for shift_id in upto for r in by_shift.get(shift_id, [])]
    return out


class References:
    """Reference cycles for one shift, loaded once (or from prefetch() rows)."""

    def __init__(
        self, db: Session, tenant: dict, shift: DispatchShift, routes: Optional[dict] = None, rows: Optional[list] = None,
    ):
        self.shift_id = shift.id
        self.routes = routes if routes is not None else {
            r.id: r for r in db.query(DispatchRoute).filter_by(**scope(tenant)).all()
        }
        if rows is None:
            window = (
                select(DispatchShift.id)
                .filter_by(**scope(tenant))
                .where(DispatchShift.starts_at <= shift.starts_at)
                .order_by(DispatchShift.starts_at.desc())
                .limit(REFERENCE_SHIFTS)
            )
            rows = _cycle_rows(db, tenant, window)
        self.history: dict[int, list[float]] = {}
        self.this_shift: dict[int, list[float]] = {}
        for route_id, shift_id, cycle, flags in rows:
            if _OUTLIER_FLAGS.intersection(flags or []):
                continue
            self.history.setdefault(route_id, []).append(float(cycle))
            if shift_id == shift.id:
                self.this_shift.setdefault(route_id, []).append(float(cycle))
        self._cache: dict[int, dict] = {}

    def route_minimum(self, route_id: Optional[int]) -> Optional[float]:
        route = self.routes.get(route_id)
        return float(route.cycle_min_minutes) if route is not None and route.cycle_min_minutes is not None else None

    def info(self, route_id: Optional[int]) -> dict:
        """{"cycle_min", "source", "cycles"}: the value, where it came from, how many cycles."""

        if route_id is None:
            return {"cycle_min": None, "source": None, "cycles": 0}
        if route_id not in self._cache:
            history = self.history.get(route_id, [])
            own = self.this_shift.get(route_id, [])
            if len(history) >= HISTORY_MIN_CYCLES:
                value = {"cycle_min": round(median(history), 1), "source": SOURCE_HISTORY, "cycles": len(history)}
            elif len(own) >= SHIFT_MIN_CYCLES:
                value = {"cycle_min": round(median(own), 1), "source": SOURCE_SHIFT, "cycles": len(own)}
            else:
                low = self.route_minimum(route_id)
                value = {"cycle_min": low, "source": SOURCE_ROUTE_MIN if low is not None else None, "cycles": 0}
            self._cache[route_id] = value
        return self._cache[route_id]

    def cycle(self, route_id: Optional[int]) -> Optional[float]:
        """The route's reference cycle in minutes, or None if nothing is known."""

        return self.info(route_id)["cycle_min"]

    def source(self, route_id: Optional[int]) -> Optional[str]:
        return self.info(route_id)["source"]

    def measured(self, route_id: Optional[int]) -> bool:
        """True when the cycle comes from logged cycles, not the route's minimum."""

        return self.source(route_id) in (SOURCE_HISTORY, SOURCE_SHIFT)
