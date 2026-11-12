"""
Derived analytics, Phase D5: 01 Overview, 06 Productivity, the 02 live
board (read-only lanes, decision T7) and the shift's event feed.

Read only: nothing here writes a record. Every number follows the
measurement rules: tonnes are nominal (a missing load factor makes a
total unknown, never 0), cycles are load to load and leave out cycles
that span a delay, queue is an estimate, plan "so far" spreads planned
stoppages over the shift. Truck stages on the live board are estimated
from the load log (no GPS) and are always marked as estimates.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy import distinct, func
from sqlalchemy.orm import Session

from app.models.dispatch import DispatchDelayReason, DispatchMaterial, DispatchPoint, DispatchRoute, DispatchShiftPattern
from app.models.dispatch_records import (
    DispatchAssignment,
    DispatchDelay,
    DispatchPlanItem,
    DispatchPlanLoader,
    DispatchPlanTruck,
    DispatchShift,
    DispatchShiftPlan,
    DispatchTrip,
    DispatchTripEvent,
)
from app.models.dispatch_reports import DispatchAlert, DispatchHandoverNote, DispatchShiftReport
from app.models.equipment import Equipment
from app.services.dispatch import cycle_reference, delay_service, plan_service, rules, shift_service
from app.services.dispatch.common import as_utc, iso, scope

# Overview targets for the KPI states (provisional, board 01 is not classified, T6).
AVAILABILITY_TARGET = 0.90
UTILISATION_TARGET = 0.80
# Plan-so-far percent: at or above OK, at or above WATCH = watch, below = behind.
PCT_OK, PCT_WATCH = 95.0, 90.0
# Match factor bands for the lane and excavator verdicts.
MATCH_HIGH, MATCH_LOW = 1.2, 0.8
# Elapsed working minutes before a forecast is shown.
FORECAST_MIN_ELAPSED = 30.0
DEFAULT_LOAD_MIN = 4.5
# A truck with no load for this many route cycles is "overdue" on 02.
OVERDUE_CYCLES = 2


def _minutes(later, earlier) -> float:
    return (as_utc(later) - as_utc(earlier)).total_seconds() / 60.0


def _tonnes(trips) -> Optional[float]:
    if any(t.nominal_t is None for t in trips):
        return None
    return round(sum(float(t.nominal_t) for t in trips), 1)


def _pct(done, planned) -> Optional[float]:
    if done is None or not planned:
        return None
    return round(float(done) / float(planned) * 100.0, 1)


def _state(pct: Optional[float]) -> Optional[str]:
    if pct is None:
        return None
    return "ok" if pct >= PCT_OK else "watch" if pct >= PCT_WATCH else "behind"


def _avg(values) -> Optional[float]:
    values = [float(v) for v in values if v is not None]
    return round(sum(values) / len(values), 1) if values else None


def _clean_cycles(trips) -> list[float]:
    return [float(t.cycle_min) for t in trips if t.cycle_min is not None and not t.cycle_spans_delay]


def _most_common(values):
    values = [v for v in values if v is not None]
    return Counter(values).most_common(1)[0][0] if values else None


class _Period:
    """
    What productivity needs for many shifts, read in about a dozen queries
    (instead of ~35 per shift). Grouped by shift; orders match the
    per-shift queries in _Shift and delay_service.
    """

    def __init__(self, db: Session, tenant: dict, shifts: list[DispatchShift]):
        ids = [s.id for s in shifts]
        self.equipment = {e.id: e for e in db.query(Equipment).filter_by(**scope(tenant)).all()}
        self.materials = {m.id: m for m in db.query(DispatchMaterial).filter_by(**scope(tenant)).all()}
        self.points = {p.id: p for p in db.query(DispatchPoint).filter_by(**scope(tenant)).all()}
        self.routes = {r.id: r for r in db.query(DispatchRoute).filter_by(**scope(tenant)).all()}

        def grouped(rows, key="shift_id"):
            out: dict[int, list] = {}
            for row in rows:
                out.setdefault(getattr(row, key), []).append(row)
            return out

        self.trips = grouped(
            db.query(DispatchTrip).filter_by(**scope(tenant)).filter(DispatchTrip.shift_id.in_(ids), DispatchTrip.status != "void")
            .order_by(DispatchTrip.loaded_at, DispatchTrip.id).all()
        )
        self.delays = grouped(
            db.query(DispatchDelay).filter_by(**scope(tenant)).filter(DispatchDelay.shift_id.in_(ids), DispatchDelay.status != "void").all()
        )
        self.assignments = grouped(
            db.query(DispatchAssignment).filter_by(**scope(tenant)).filter(DispatchAssignment.shift_id.in_(ids))
            .order_by(DispatchAssignment.valid_from, DispatchAssignment.id).all()
        )
        self.plans: dict[int, DispatchShiftPlan] = {}
        for plan in (
            db.query(DispatchShiftPlan).filter_by(**scope(tenant), status="published")
            .filter(DispatchShiftPlan.shift_id.in_(ids)).order_by(DispatchShiftPlan.id).all()
        ):
            self.plans.setdefault(plan.shift_id, plan)
        plan_ids = [p.id for p in self.plans.values()]
        self.lines = grouped(
            db.query(DispatchPlanLoader).filter_by(**scope(tenant)).filter(DispatchPlanLoader.plan_id.in_(plan_ids))
            .order_by(DispatchPlanLoader.id).all(), "plan_id",
        ) if plan_ids else {}
        self.items = grouped(
            db.query(DispatchPlanItem).filter_by(**scope(tenant)).filter(DispatchPlanItem.plan_id.in_(plan_ids)).all(), "plan_id",
        ) if plan_ids else {}
        self.split = dict(
            db.query(DispatchTrip.shift_id, func.count(distinct(DispatchTripEvent.trip_id)))
            .join(DispatchTripEvent, DispatchTripEvent.trip_id == DispatchTrip.id)
            .filter_by(**scope(tenant))
            .filter(DispatchTrip.shift_id.in_(ids), DispatchTrip.status != "void")
            .group_by(DispatchTrip.shift_id).all()
        )
        self.cycle_rows = cycle_reference.prefetch(db, tenant, shifts)

    def plan_items(self, shift_id) -> list:
        plan = self.plans.get(shift_id)
        return self.items.get(plan.id, []) if plan is not None else []


class _Shift:
    """One shift's records, loaded once (or taken from a _Period read)."""

    def __init__(self, db: Session, tenant: dict, shift: DispatchShift, now: datetime, period: Optional[_Period] = None):
        self.shift = shift
        self.now = as_utc(now)
        self.start = as_utc(shift.starts_at)
        self.end = as_utc(shift.ends_at)
        self.until = min(self.now, self.end)
        if period is not None:
            # Productivity: no plan check (only working hours are needed) and no queries.
            self.equipment, self.materials = period.equipment, period.materials
            self.points, self.routes = period.points, period.routes
            self.trips = period.trips.get(shift.id, [])
            self.plan = period.plans.get(shift.id)
            self.lines = period.lines.get(self.plan.id, []) if self.plan is not None else []
            self.refs = cycle_reference.References(db, tenant, shift, self.routes, rows=period.cycle_rows.get(shift.id, []))
            self.check = None
            hours = plan_service.working_hours(shift, period.plan_items(shift.id)) if self.plan is not None else 0
            self.history = period.assignments.get(shift.id, [])
        else:
            self.equipment = {e.id: e for e in db.query(Equipment).filter_by(**scope(tenant)).all()}
            self.materials = {m.id: m for m in db.query(DispatchMaterial).filter_by(**scope(tenant)).all()}
            self.points = {p.id: p for p in db.query(DispatchPoint).filter_by(**scope(tenant)).all()}
            self.routes = {r.id: r for r in db.query(DispatchRoute).filter_by(**scope(tenant)).all()}
            self.trips = (
                db.query(DispatchTrip)
                .filter_by(**scope(tenant), shift_id=shift.id)
                .filter(DispatchTrip.status != "void")
                .order_by(DispatchTrip.loaded_at, DispatchTrip.id)
                .all()
            )
            self.plan = plan_service.published_plan(db, tenant, shift.id)
            self.lines = (
                db.query(DispatchPlanLoader).filter_by(**scope(tenant), plan_id=self.plan.id).order_by(DispatchPlanLoader.id).all()
                if self.plan is not None else []
            )
            self.refs = cycle_reference.References(db, tenant, shift, self.routes)  # T8, one query
            self.check = plan_service.check_plan(db, tenant, self.plan, self.refs) if self.plan is not None else None
            hours = (self.check or {}).get("working_hours") or 0
            self.history = (
                db.query(DispatchAssignment)
                .filter_by(**scope(tenant), shift_id=shift.id)
                .order_by(DispatchAssignment.valid_from, DispatchAssignment.id)
                .all()
            )
        self.assigned = [
            a for a in self.history
            if as_utc(a.valid_from) <= self.until and (a.valid_to is None or as_utc(a.valid_to) > self.until)
        ]
        self.open_delays = (
            db.query(DispatchDelay)
            .filter_by(**scope(tenant), ended_at=None)
            .filter(DispatchDelay.status != "void", DispatchDelay.started_at <= self.until)
            .all()
        ) if self.now < self.end else []

        total = _minutes(self.end, self.start)
        working = float(hours) * 60.0 or total
        elapsed = max(_minutes(self.until, self.start), 0.0)
        self.total_min = total
        self.working_min = working
        self.elapsed_min = elapsed
        # Planned stoppages are spread over the shift for "so far".
        self.elapsed_working = elapsed * (working / total) if total else 0.0

    def code(self, equipment_id) -> Optional[str]:
        unit = self.equipment.get(equipment_id)
        return unit.code if unit is not None else None

    def so_far(self, planned) -> Optional[float]:
        value = rules.plan_so_far(planned, self.elapsed_working, self.working_min) if planned else None
        return round(value, 1) if value is not None else None

    def forecast(self, done) -> Optional[float]:
        if done is None or self.elapsed_working < FORECAST_MIN_ELAPSED:
            return None
        if self.now >= self.end:
            return round(float(done), 1)
        rate = float(done) / self.elapsed_working
        return round(float(done) + rate * max(self.working_min - self.elapsed_working, 0.0), 1)

    def line_for(self, loader_id):
        return next((line for line in self.lines if line.loader_equipment_id == loader_id), None)

    def route_label(self, line) -> Optional[str]:
        if line is None:
            return None
        load = self.points.get(line.load_point_id)
        dump = self.points.get(line.dump_point_id)
        route = self.routes.get(line.route_id)
        label = f"{(load.name or load.code) if load else '—'} → {(dump.name or dump.code) if dump else '—'}"
        if route is not None and route.distance_km is not None:
            label += f" · {float(route.distance_km):g} km"
        return label

    def load_time(self, line) -> Optional[float]:
        return 60.0 / float(line.planned_loads_per_hour) if line is not None and line.planned_loads_per_hour else None

    def reference(self, route_id) -> Optional[float]:
        return self.refs.cycle(route_id)

    def trucks_at(self, loader_id) -> list[int]:
        return [a.truck_equipment_id for a in self.assigned if a.loader_equipment_id == loader_id]

    def match(self, line, trucks: int) -> Optional[float]:
        load_time = self.load_time(line)
        reference = self.reference(line.route_id) if line is not None else None
        value = rules.match_factor(trucks, load_time, reference)
        return round(value, 2) if value is not None else None

    def assigned_truck_minutes(self, loader_id) -> float:
        """Truck-minutes the loader had trucks assigned, inside the shift so far."""

        total = 0.0
        for a in self.history:
            if a.loader_equipment_id != loader_id:
                continue
            start = max(as_utc(a.valid_from), self.start)
            end = min(as_utc(a.valid_to) if a.valid_to is not None else self.until, self.until)
            if end > start:
                total += _minutes(end, start)
        return total


def _verdict(match: Optional[float], trucks: int) -> str:
    if trucks == 0:
        return "no_trucks"
    if match is None:
        return "unknown"
    return "too_many" if match > MATCH_HIGH else "too_few" if match < MATCH_LOW else "balanced"


# ------------------------------------------------------------
# 01 Overview
# ------------------------------------------------------------

def _history(db: Session, tenant: dict, shift: DispatchShift, now: datetime, count: int = 7) -> list[dict]:
    rows = (
        db.query(DispatchShift)
        .filter_by(**scope(tenant))
        .filter(DispatchShift.starts_at <= shift.starts_at)
        .order_by(DispatchShift.starts_at.desc())
        .limit(count)
        .all()
    )
    patterns = {p.id: p for p in db.query(DispatchShiftPattern).filter_by(**scope(tenant)).all()}
    out = []
    for row in reversed(rows):
        report = db.query(DispatchShiftReport).filter_by(**scope(tenant), shift_id=row.id, status="approved").first()
        if report is not None and report.snapshot:
            totals = report.snapshot.get("totals", {})
            done, planned = totals.get("nominal_t"), totals.get("planned_t")
        else:
            trips = (
                db.query(DispatchTrip).filter_by(**scope(tenant), shift_id=row.id)
                .filter(DispatchTrip.status != "void").all()
            )
            plan = plan_service.published_plan(db, tenant, row.id)
            done = _tonnes(trips)
            planned = plan_service.check_plan(db, tenant, plan).get("total_nominal_t") if plan is not None else None
        pattern = patterns.get(row.pattern_id)
        out.append({
            "shift_id": row.id,
            "pattern_code": pattern.code if pattern else None,
            "pattern_name": pattern.name if pattern else None,
            "pattern_name_en": pattern.name_en if pattern else None,
            "shift_date": row.shift_date.isoformat(),
            "starts_at": iso(row.starts_at),
            "done_t": done,
            "planned_t": planned,
            "pct": _pct(done, planned),
            "approved": report is not None,
            "current": as_utc(row.starts_at) <= as_utc(now) < as_utc(row.ends_at),
        })
    return out


def overview(db: Session, tenant: dict, shift: DispatchShift, now: datetime) -> dict:
    s = _Shift(db, tenant, shift, now)
    check = s.check or {}
    done_t = _tonnes(s.trips)
    planned_t = check.get("total_nominal_t")
    planned_trips = check.get("total_trips")
    so_far_t, so_far_trips = s.so_far(planned_t), s.so_far(planned_trips)

    materials = []
    by_material = {row["material_id"]: row for row in check.get("by_material", [])}
    for material_id in dict.fromkeys([line.material_id for line in s.lines if line.material_id] + [t.material_id for t in s.trips]):
        mine = [t for t in s.trips if t.material_id == material_id]
        planned = by_material.get(material_id, {}).get("nominal_t")
        material = s.materials.get(material_id)
        dumps = {line.dump_point_id for line in s.lines if line.material_id == material_id}
        done = _tonnes(mine)
        target = s.so_far(planned)
        materials.append({
            "material_id": material_id,
            "name": material.name if material else None,
            "kind": material.kind if material else None,
            "done_t": done,
            "so_far_t": target,
            "pct": _pct(done, target),
            "state": _state(_pct(done, target)),
            "dump_point": (s.points[next(iter(dumps))].name if len(dumps) == 1 and next(iter(dumps)) in s.points else None),
            "trips": len(mine),
        })

    model = delay_service.time_model(db, tenant, shift, now)
    technical_now = {d.equipment_id for d in s.open_delays if d.category == "technical"}
    cycles = _clean_cycles(s.trips)
    cycle_by_material = []
    for material_id in dict.fromkeys(t.material_id for t in s.trips):
        values = _clean_cycles(t for t in s.trips if t.material_id == material_id)
        if values:
            cycle_by_material.append({"name": s.materials[material_id].name if material_id in s.materials else None,
                                      "avg": _avg(values), "min": round(min(values), 1), "max": round(max(values), 1)})

    computed = delay_service.computed_delays(db, tenant, shift, s.refs)
    loaders = []
    for loader_id in dict.fromkeys([line.loader_equipment_id for line in s.lines] + [a.loader_equipment_id for a in s.assigned if a.loader_equipment_id]):
        line = s.line_for(loader_id)
        trucks = s.trucks_at(loader_id)
        mine = [t for t in s.trips if t.loader_equipment_id == loader_id]
        target = s.so_far(line.planned_trips) if line is not None and line.planned_trips else None
        match = s.match(line, len(trucks)) if line is not None else None
        queue = sum(computed["queue"].get(t, 0.0) for t in {x.truck_equipment_id for x in mine})
        material = s.materials.get(line.material_id) if line is not None else None
        loaders.append({
            "loader_equipment_id": loader_id,
            "loader": s.code(loader_id),
            "material": material.name if material else None,
            "trucks": len(trucks),
            "trips": len(mine),
            "so_far_trips": target,
            "pct": _pct(len(mine), target),
            "match_factor": match,
            "verdict": _verdict(match, len(trucks)),
            "route": s.route_label(line),
            # T8: the cycle the match factor used and where it came from.
            "reference_cycle_min": s.refs.cycle(line.route_id) if line is not None else None,
            "reference_source": s.refs.source(line.route_id) if line is not None else None,
            "waiting_min": round(computed["waiting"].get(loader_id) or 0.0, 1) if loader_id in computed["waiting"] else None,
            "queue_min": round(queue, 1),
        })

    delays = delay_service.list_delays(db, tenant, shift_id=shift.id, now=now)
    by_category = {key: 0.0 for key in ("planned", "operating", "technical")}
    labels: dict[str, set] = {}
    for item in delays["items"] + delays["computed"]:
        if item.get("status") != "void":
            labels.setdefault(item["reason_code"], set()).add(item.get("equipment"))
    top = []
    for row in delays["by_reason"]:
        by_category[row["category"]] = by_category.get(row["category"], 0.0) + row["minutes"]
        units = sorted(x for x in labels.get(row["reason_code"], set()) if x)
        top.append({**row, "equipment": units[0] if len(units) == 1 else None, "machines": len(units)})
    controllable = sum(r["minutes"] for r in delays["computed"])
    open_delays = [
        item for item in delays["items"]
        if item["ended_at"] is None and item["status"] != "void"
    ][:8]

    alerts = (
        db.query(DispatchAlert)
        .filter_by(**scope(tenant), shift_id=shift.id)
        .filter(DispatchAlert.status.in_(("active", "acknowledged")))
        .count()
    )

    hourly = []
    hour = s.start
    cumulative = 0.0
    while hour < s.end:
        nxt = hour + timedelta(hours=1)
        mine = [t for t in s.trips if hour <= as_utc(t.loaded_at) < nxt]
        tonnes = sum(float(t.nominal_t) for t in mine if t.nominal_t is not None)
        reached = hour < s.until
        if reached:
            cumulative += tonnes
        elapsed = min(_minutes(nxt, s.start), s.total_min)
        plan_cum = rules.plan_so_far(planned_t, elapsed * (s.working_min / s.total_min), s.working_min) if planned_t else None
        hourly.append({
            "hour_start": iso(hour),
            "tonnes": round(tonnes, 1) if reached else None,
            "cumulative_t": round(cumulative, 1) if reached else None,
            "plan_cumulative_t": round(plan_cum, 1) if plan_cum is not None else None,
            "trips": len(mine) if reached else None,
        })
        hour = nxt

    return {
        "shift": shift_service.serialize(db, tenant, shift),
        "as_of": iso(s.until),
        "elapsed_pct": round(s.elapsed_min / s.total_min * 100.0, 1) if s.total_min else None,
        "remaining_min": round(max(_minutes(s.end, s.now), 0.0)),
        "has_plan": s.plan is not None,
        "totals": {
            "done_t": done_t,
            "known_t": round(sum(float(t.nominal_t) for t in s.trips if t.nominal_t is not None), 1),
            "trips_without_factor": sum(1 for t in s.trips if t.nominal_t is None),
            "so_far_t": so_far_t,
            "pct": _pct(done_t, so_far_t),
            "state": _state(_pct(done_t, so_far_t)),
            "trips": len(s.trips),
            "so_far_trips": so_far_trips,
            "trips_pct": _pct(len(s.trips), so_far_trips),
            "trips_state": _state(_pct(len(s.trips), so_far_trips)),
            "planned_t": planned_t,
            "planned_trips": planned_trips,
            "forecast_t": s.forecast(done_t),
        },
        "materials": materials,
        "availability": {
            "value": model["availability"],
            "target": AVAILABILITY_TARGET,
            "state": None if model["availability"] is None else "ok" if model["availability"] >= AVAILABILITY_TARGET else "watch",
            "trucks_in_repair": len(technical_now & {e.id for e in s.equipment.values() if e.dispatch_role == "haul"}),
        },
        "utilisation": {
            "value": model["utilisation"],
            "target": UTILISATION_TARGET,
            "state": None if model["utilisation"] is None else "ok" if model["utilisation"] >= UTILISATION_TARGET else "watch",
            "queue_min": model["queue_estimated"],
        },
        "cycle": {"avg": _avg(cycles), "by_material": cycle_by_material},
        "loaders": loaders,
        "delays": {
            "total_min": round(sum(by_category.values()), 1),
            "by_category": {k: round(v, 1) for k, v in by_category.items()},
            "top": top[:3],
            "controllable_min": round(controllable, 1),
            "open": open_delays,
        },
        "alerts_open": alerts,
        "hourly": hourly,
        "history": _history(db, tenant, shift, now),
        "reliability": {
            "phone": sum(1 for t in s.trips if t.source == "checker_phone"),
            "radio": sum(1 for t in s.trips if t.source == "dispatcher_radio"),
            "excel": sum(1 for t in s.trips if t.source == "excel"),
            "open": sum(1 for t in s.trips if t.lifecycle == "open"),
            "weighed": False,
        },
    }


# ------------------------------------------------------------
# 06 Productivity
# ------------------------------------------------------------

def shifts_between(db: Session, tenant: dict, first: date, last: date) -> list[DispatchShift]:
    return (
        db.query(DispatchShift)
        .filter_by(**scope(tenant))
        .filter(DispatchShift.shift_date >= first, DispatchShift.shift_date <= last)
        .order_by(DispatchShift.starts_at)
        .all()
    )


def _shift_parts(db: Session, tenant: dict, shifts: list[DispatchShift], now: datetime):
    """(shift, _Shift, computed delays, truck minutes, period) for each started shift, from one _Period read."""

    started = [s for s in shifts if as_utc(s.starts_at) < as_utc(now)]
    if not started:
        return
    period = _Period(db, tenant, started)
    for shift in started:
        s = _Shift(db, tenant, shift, now, period=period)
        computed = delay_service.computed_delays(
            db, tenant, shift, s.refs, trips=s.trips, routes=period.routes,
            load_times={line.loader_equipment_id: s.load_time(line) for line in s.lines},
        )
        minutes = delay_service.truck_minutes(
            db, tenant, shift, now, trips=s.trips, assigned_trucks=[a.truck_equipment_id for a in s.history],
            delays=period.delays.get(shift.id, []), plan_items=period.plan_items(shift.id), computed=computed,
        )
        yield shift, s, computed, minutes, period


class _FleetSum:
    """Totals over shifts: tonnes, worked hours, cycles, queue and waiting."""

    def __init__(self):
        self.tonnes_known, self.missing, self.worked, self.queue, self.waiting, self.trips = 0.0, 0, 0.0, 0.0, 0.0, 0
        self.cycles: list[float] = []

    def add(self, trips, computed: dict, minutes: dict) -> None:
        self.trips += len(trips)
        self.missing += sum(1 for t in trips if t.nominal_t is None)
        self.tonnes_known += sum(float(t.nominal_t) for t in trips if t.nominal_t is not None)
        self.cycles += _clean_cycles(trips)
        self.worked += sum(row["worked"] for row in minutes.values())
        self.queue += sum(row["queue"] for row in minutes.values())
        self.waiting += sum(v or 0.0 for v in computed["waiting"].values())

    def result(self) -> dict:
        tonnes = None if self.missing else self.tonnes_known
        return {
            "trips": self.trips,
            "tonnes": round(tonnes, 1) if tonnes is not None else None,
            "worked_h": round(self.worked / 60.0, 1),
            "tph": round(tonnes / (self.worked / 60.0), 1) if tonnes is not None and self.worked > 0 else None,
            "avg_cycle": _avg(self.cycles),
            "queue_per_trip": round(self.queue / self.trips, 1) if self.trips else None,
            "queue_min": round(self.queue, 1),
            "waiting_min": round(self.waiting, 1),
        }


def _fleet(db: Session, tenant: dict, shifts: list[DispatchShift], now: datetime) -> dict:
    """Totals over shifts: tonnes, worked hours, cycles, queue and waiting."""

    total = _FleetSum()
    for _shift, s, computed, minutes, _period in _shift_parts(db, tenant, shifts, now):
        total.add(s.trips, computed, minutes)
    return total.result()


def productivity(db: Session, tenant: dict, shifts: list[DispatchShift], now: datetime) -> dict:
    now = as_utc(now)
    trucks: dict[int, dict] = {}
    loaders: dict[int, dict] = {}
    routes: dict[int, list[float]] = {}
    route_trucks: dict[int, set] = {}  # trucks with cycles on a route
    route_trips: Counter = Counter()
    split_trips = 0
    fleet = _FleetSum()
    period = None

    for shift, s, computed, minutes, period in _shift_parts(db, tenant, shifts, now):
        fleet.add(s.trips, computed, minutes)
        split_trips += period.split.get(shift.id, 0)
        for trip in s.trips:
            row = trucks.setdefault(trip.truck_equipment_id, {
                "trips": 0, "known_t": 0.0, "missing": 0, "worked_min": 0.0, "cycles": [], "routes": [], "loaders": [],
            })
            row["trips"] += 1
            if trip.nominal_t is None:
                row["missing"] += 1
            else:
                row["known_t"] += float(trip.nominal_t)
            row["routes"].append(trip.route_id)
            row["loaders"].append(trip.loader_equipment_id)
            if trip.cycle_min is not None and not trip.cycle_spans_delay:
                row["cycles"].append(float(trip.cycle_min))
                if trip.route_id is not None:
                    routes.setdefault(trip.route_id, []).append(float(trip.cycle_min))
                    route_trucks.setdefault(trip.route_id, set()).add(trip.truck_equipment_id)
            if trip.route_id is not None:
                route_trips[trip.route_id] += 1
        for truck_id, values in minutes.items():
            trucks.setdefault(truck_id, {
                "trips": 0, "known_t": 0.0, "missing": 0, "worked_min": 0.0, "cycles": [], "routes": [], "loaders": [],
            })["worked_min"] += values["worked"]

        loader_ids = set(line.loader_equipment_id for line in s.lines) | {t.loader_equipment_id for t in s.trips}
        for loader_id in loader_ids:
            line = s.line_for(loader_id)
            mine = [t for t in s.trips if t.loader_equipment_id == loader_id]
            row = loaders.setdefault(loader_id, {
                "loads": 0, "known_t": 0.0, "missing": 0, "load_times": [], "waiting": 0.0, "materials": [],
                "truck_minutes": 0.0, "elapsed": 0.0, "match_parts": [],
            })
            row["loads"] += len(mine)
            row["known_t"] += sum(float(t.nominal_t) for t in mine if t.nominal_t is not None)
            row["missing"] += sum(1 for t in mine if t.nominal_t is None)
            row["materials"] += [t.material_id for t in mine] or ([line.material_id] if line is not None else [])
            if s.load_time(line) is not None:
                row["load_times"].append(s.load_time(line))
            row["waiting"] += computed["waiting"].get(loader_id) or 0.0
            avg_trucks = s.assigned_truck_minutes(loader_id) / s.elapsed_min if s.elapsed_min else 0.0
            match = rules.match_factor(avg_trucks, s.load_time(line), s.reference(line.route_id) if line is not None else None) \
                if avg_trucks > 0 else (0.0 if line is not None else None)
            if match is not None:
                row["match_parts"].append((match, s.elapsed_min))

    route_avg = {route_id: sum(v) / len(v) for route_id, v in routes.items() if v}
    if period is None:  # no started shift: the names still come from the lookups
        period = _Period(db, tenant, [])
    equipment, materials, route_rows, points = period.equipment, period.materials, period.routes, period.points

    def route_label(route_id) -> Optional[str]:
        route = route_rows.get(route_id)
        if route is None:
            return None
        load, dump = points.get(route.from_point_id), points.get(route.to_point_id)
        label = f"{(load.name or load.code) if load else '?'} → {(dump.name or dump.code) if dump else '?'}"
        return label + (f" · {float(route.distance_km):g} km" if route.distance_km is not None else "")

    truck_rows = []
    for truck_id, row in trucks.items():
        if not row["trips"] and not row["worked_min"]:
            continue
        tonnes = None if row["missing"] else round(row["known_t"], 1)
        hours = row["worked_min"] / 60.0
        cycle = _avg(row["cycles"])
        route_id = _most_common(row["routes"])
        # A truck alone on its route has nothing to be compared with.
        baseline = route_avg.get(route_id) if len(route_trucks.get(route_id, ())) > 1 else None
        truck_rows.append({
            "truck_equipment_id": truck_id,
            "truck": equipment[truck_id].code if truck_id in equipment else None,
            "loader": equipment[_most_common(row["loaders"])].code if _most_common(row["loaders"]) in equipment else None,
            "route": route_label(route_id),
            "trips": row["trips"],
            "tonnes": tonnes,
            "worked_h": round(hours, 1),
            "tph": round(tonnes / hours, 1) if tonnes is not None and hours > 0 else None,
            "avg_cycle": cycle,
            # Positive = faster than the route's average.
            "vs_route_pct": round((baseline - cycle) / baseline * 100.0) if cycle is not None and baseline else None,
        })
    truck_rows.sort(key=lambda r: (r["tph"] is None, -(r["tph"] or 0)))

    loader_rows = []
    for loader_id, row in loaders.items():
        parts = row["match_parts"]
        weight = sum(w for _m, w in parts)
        match = round(sum(m * w for m, w in parts) / weight, 2) if weight else None
        material_id = _most_common(row["materials"])
        loader_rows.append({
            "loader_equipment_id": loader_id,
            "loader": equipment[loader_id].code if loader_id in equipment else None,
            "material": materials[material_id].name if material_id in materials else None,
            "loads": row["loads"],
            "tonnes": None if row["missing"] else round(row["known_t"], 1),
            "load_time_min": _avg(row["load_times"]),
            "waiting_min": round(row["waiting"], 1),
            "match_factor": match,
            "verdict": _verdict(match, 1 if match else 0) if match is not None else "unknown",
        })
    loader_rows.sort(key=lambda r: r["loader"] or "")

    route_rows_out = [
        {"route_id": route_id, "route": route_label(route_id), "trips": route_trips[route_id],
         "avg_cycle": round(route_avg[route_id], 1) if route_id in route_avg else None,
         "split": None}
        for route_id in sorted(route_trips, key=lambda r: -route_trips[r])
    ]

    return {
        "shifts": len([x for x in shifts if as_utc(x.starts_at) < now]),
        "fleet": {**fleet.result(), "trips_with_split": split_trips},
        "trucks": truck_rows,
        "loaders": loader_rows,
        "routes": route_rows_out,
    }


# ------------------------------------------------------------
# 02 Live board (read-only lanes) and the event feed
# ------------------------------------------------------------

def _stage(s: _Shift, truck_id: int, loader_id: int, line) -> dict:
    """Where a truck probably is, from its last load (no GPS). The moving
    stages are estimates; "assigned" (no load yet) and "overdue" (no load
    for two cycles) are facts from the load log, so they carry no ≈."""

    delay = next((d for d in s.open_delays if d.equipment_id == truck_id), None)
    if delay is not None:
        return {"stage": "breakdown" if delay.category == "technical" else "delay",
                "since": iso(delay.started_at), "estimated": False}
    last = next((t for t in reversed(s.trips) if t.truck_equipment_id == truck_id), None)
    moved = next((a for a in reversed(s.history) if a.truck_equipment_id == truck_id
                  and a.loader_equipment_id == loader_id and a.source != "plan"), None)
    if last is None:
        return {"stage": "assigned", "since": iso(moved.valid_from) if moved else None, "estimated": False}
    if last.loader_equipment_id != loader_id:
        return {"stage": "moving", "since": iso(moved.valid_from) if moved else iso(last.loaded_at), "estimated": True}
    since = _minutes(s.until, last.loaded_at)
    load_time = s.load_time(line) or DEFAULT_LOAD_MIN
    cycle = s.reference(line.route_id) if line is not None else None
    if since < load_time:
        stage = "loading"
    elif cycle is None:
        stage = "away"
    elif since < cycle * 0.5:
        stage = "hauling"
    elif since < cycle * 0.6:
        stage = "dumping"
    elif since < cycle:
        stage = "returning"
    elif since < cycle * OVERDUE_CYCLES:
        stage = "queue"
    else:
        stage = "overdue"  # no load for two cycles: too long to guess where it is
    return {"stage": stage, "since": iso(last.loaded_at), "estimated": stage != "overdue"}


def live(db: Session, tenant: dict, shift: DispatchShift, now: datetime, after: Optional[datetime] = None) -> dict:
    s = _Shift(db, tenant, shift, now)
    check = s.check or {}
    done_t = _tonnes(s.trips)
    drivers = {}
    if s.plan is not None:
        for row in db.query(DispatchPlanTruck).filter_by(**scope(tenant)).filter(
            DispatchPlanTruck.plan_loader_id.in_([line.id for line in s.lines] or [0])
        ):
            drivers[row.truck_equipment_id] = row.driver_name

    lanes = []
    for loader_id in dict.fromkeys([line.loader_equipment_id for line in s.lines] + [a.loader_equipment_id for a in s.assigned if a.loader_equipment_id]):
        line = s.line_for(loader_id)
        truck_ids = s.trucks_at(loader_id)
        mine = [t for t in s.trips if t.loader_equipment_id == loader_id]
        target = s.so_far(line.planned_trips) if line is not None and line.planned_trips else None
        match = s.match(line, len(truck_ids)) if line is not None else None
        material = s.materials.get(line.material_id) if line is not None else None
        trucks = []
        for truck_id in truck_ids:
            done = [t for t in s.trips if t.truck_equipment_id == truck_id]
            trucks.append({
                "truck_equipment_id": truck_id,
                "truck": s.code(truck_id),
                "driver": drivers.get(truck_id),
                "trips": len(done),
                "last_load_at": iso(done[-1].loaded_at) if done else None,
                **_stage(s, truck_id, loader_id, line),
            })
        lanes.append({
            "loader_equipment_id": loader_id,
            "loader": s.code(loader_id),
            "material": material.name if material else None,
            "operator": line.operator_name if line is not None else None,
            "route": s.route_label(line),
            "trips": len(mine),
            "so_far_trips": target,
            "pct": _pct(len(mine), target),
            "match_factor": match,
            "verdict": _verdict(match, len(truck_ids)),
            # T8: the cycle behind the match factor and the truck stages.
            "reference_cycle_min": s.refs.cycle(line.route_id) if line is not None else None,
            "reference_source": s.refs.source(line.route_id) if line is not None else None,
            "in_delay": any(d.equipment_id == loader_id for d in s.open_delays),
            "trucks": trucks,
        })

    on_lanes = {t["truck_equipment_id"] for lane in lanes for t in lane["trucks"]}
    reasons = {r.id: r.name for r in db.query(DispatchDelayReason).filter_by(**scope(tenant)).all()}
    idle = []
    haul = [e for e in s.equipment.values() if e.dispatch_role == "haul" and e.is_active]
    for unit in sorted(haul, key=lambda e: e.code):
        if unit.id in on_lanes:
            continue  # shown on its lane, with a delay stage if it has one
        delay = next((d for d in s.open_delays if d.equipment_id == unit.id), None)
        assignment = next((a for a in s.assigned if a.truck_equipment_id == unit.id), None)
        if delay is None and assignment is None:
            state = "not_planned"
        elif delay is None:
            state = "unassigned"
        else:
            state = "breakdown" if delay.category == "technical" else "delay"
        idle.append({
            "truck_equipment_id": unit.id, "truck": unit.code, "driver": drivers.get(unit.id), "state": state,
            "since": iso(delay.started_at) if delay is not None else None,
            "reason_id": delay.reason_id if delay is not None else None,
            "reason": reasons.get(delay.reason_id) if delay is not None else None,
            "note": delay.note if delay is not None else None,
        })
    support = [
        {"equipment_id": e.id, "code": e.code, "equipment_class": e.equipment_class,
         "in_delay": any(d.equipment_id == e.id for d in s.open_delays)}
        for e in sorted(s.equipment.values(), key=lambda e: e.code)
        if e.dispatch_role == "support" and e.is_active
    ]
    working = sum(1 for lane in lanes for t in lane["trucks"] if t["stage"] not in ("delay", "breakdown"))
    alerts = (
        db.query(DispatchAlert).filter_by(**scope(tenant), shift_id=shift.id, status="active").count()
    )
    return {
        "shift": shift_service.serialize(db, tenant, shift),
        "server_now": iso(s.now),
        "remaining_min": round(max(_minutes(s.end, s.now), 0.0)),
        "kpis": {
            "trips": len(s.trips),
            "so_far_trips": s.so_far(check.get("total_trips")),
            "done_t": done_t,
            "so_far_t": s.so_far(check.get("total_nominal_t")),
            "trucks_working": working,
            "trucks_total": len(haul),
            "alerts_active": alerts,
            "avg_cycle": _avg(_clean_cycles(s.trips)),
            "forecast_t": s.forecast(done_t),
            "planned_t": check.get("total_nominal_t"),
        },
        "lanes": lanes,
        "idle": idle,
        "support": support,
        "events": events(db, tenant, shift, after),
    }




def _when(*values) -> Optional[datetime]:
    for value in values:
        if value is not None:
            return as_utc(value)
    return None


def events(db: Session, tenant: dict, shift: DispatchShift, after: Optional[datetime] = None, limit: int = 60) -> dict:
    """
    What happened in the shift, newest first. Each item has the time it
    happened (`at`) and the time it was saved (`recorded_at`). The cursor
    follows the saved time, so a load entered late for an earlier time,
    or a phone sync that arrives late, still reaches the board. `after`
    is inclusive; the page drops items it has already shown by `id`.
    """

    after = as_utc(after) if after is not None else None
    names = {e.id: e.code for e in db.query(Equipment).filter_by(**scope(tenant)).all()}
    materials = {m.id: m.name for m in db.query(DispatchMaterial).filter_by(**scope(tenant)).all()}
    reasons = {r.id: r.name for r in db.query(DispatchDelayReason).filter_by(**scope(tenant)).all()}
    items: list[dict] = []

    for trip in db.query(DispatchTrip).filter_by(**scope(tenant), shift_id=shift.id).all():
        items.append({"id": f"load:{trip.id}", "kind": "load", "at": iso(trip.loaded_at),
                      "recorded_at": _when(trip.created_at, trip.received_at, trip.loaded_at),
                      "who": trip.recorded_by_name, "source": trip.source, "truck": names.get(trip.truck_equipment_id),
                      "loader": names.get(trip.loader_equipment_id), "material": materials.get(trip.material_id),
                      "void": trip.status == "void"})
        if trip.dumped_at is not None:
            items.append({"id": f"dump:{trip.id}", "kind": "dump", "at": iso(trip.dumped_at),
                          "recorded_at": _when(trip.updated_at, trip.dumped_at), "who": None,
                          "source": trip.source, "truck": names.get(trip.truck_equipment_id)})
    for delay in db.query(DispatchDelay).filter_by(**scope(tenant), shift_id=shift.id).filter(DispatchDelay.status != "void"):
        items.append({"id": f"delay:{delay.id}", "kind": "delay_start", "at": iso(delay.started_at),
                      "recorded_at": _when(delay.created_at, delay.started_at), "who": delay.recorded_by_name,
                      "source": delay.source, "equipment": names.get(delay.equipment_id), "reason": reasons.get(delay.reason_id)})
        if delay.ended_at is not None:
            items.append({"id": f"delay_end:{delay.id}", "kind": "delay_end", "at": iso(delay.ended_at),
                          "recorded_at": _when(delay.updated_at, delay.ended_at), "who": None, "source": delay.source,
                          "equipment": names.get(delay.equipment_id), "reason": reasons.get(delay.reason_id)})
    for move in db.query(DispatchAssignment).filter_by(**scope(tenant), shift_id=shift.id).filter(DispatchAssignment.source != "plan"):
        items.append({"id": f"move:{move.id}", "kind": "move", "at": iso(move.valid_from),
                      "recorded_at": _when(move.created_at, move.valid_from), "who": move.created_by_name,
                      "truck": names.get(move.truck_equipment_id), "loader": names.get(move.loader_equipment_id),
                      "reason": move.reason})
    for note in db.query(DispatchHandoverNote).filter_by(**scope(tenant), shift_id=shift.id):
        items.append({"id": f"note:{note.id}", "kind": "note", "at": iso(note.created_at),
                      "recorded_at": _when(note.created_at), "who": note.author_name, "text": note.text})
    for alert in db.query(DispatchAlert).filter_by(**scope(tenant), shift_id=shift.id):
        items.append({"id": f"alert:{alert.id}", "kind": "alert", "at": iso(alert.raised_at),
                      "recorded_at": _when(alert.raised_at), "who": None, "rule_key": alert.rule_key,
                      "severity": alert.severity, "subject": alert.subject_label})

    if after is not None:
        items = [item for item in items if item["recorded_at"] is not None and item["recorded_at"] >= after]
    cursor = max((item["recorded_at"] for item in items if item["recorded_at"] is not None), default=after)
    items.sort(key=lambda item: item["at"] or "", reverse=True)
    for item in items:
        item["recorded_at"] = iso(item["recorded_at"])
    return {"items": items[:limit], "cursor": iso(cursor)}
