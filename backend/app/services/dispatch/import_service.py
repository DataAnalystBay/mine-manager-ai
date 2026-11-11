"""
Excel / CSV import for Mine Dispatch: shift plan, trips, delays.

The same four steps as Fuel's board 07: upload -> match columns ->
check rows -> import.

* Nothing is written until every row has been checked.
* Trips and delays go through the same services as radio entry, so the
  same checks flag them for review; nominal tonnes come from the load
  factor in Setup, never from the file.
* A row that repeats a record already in the system is skipped.
* Names in the mine's file ("MT86-4", "Бутлуур") are matched to our IDs
  once and remembered.
* An import is undone whole: trips and delays are voided with a
  revision, a plan import puts the draft back as it was.

The file reading and parsing helpers come from the Fuel module for now
(decision T4); they move to a shared module after Fuel Phase 5 lands.
Column names live in import_columns.py.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Optional

from fastapi import status
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy.orm import Session

from app.models.dispatch import (
    DispatchDelayReason,
    DispatchMaterial,
    DispatchPoint,
    DispatchRoute,
    DispatchShiftPattern,
)
from app.models.dispatch_imports import ALIAS_KINDS, IMPORT_DATASETS, DispatchImportAlias, DispatchImportBatch
from app.models.dispatch_records import DispatchDelay, DispatchShift, DispatchShiftPlan, DispatchTrip
from app.models.equipment import Equipment
from app.schemas.dispatch_records import DelayCorrection, PlanUpdate
from app.services.dispatch import delay_service, plan_service, rules, setup_service, shift_service, trip_service
from app.services.dispatch.common import as_utc, error, iso, local_date, scope, user_name
from app.services.dispatch.import_columns import (
    FIELDS,
    SHEET_TITLES,
    TEMPLATE_EXAMPLES,
    DRIVER_SEPARATORS,
    TEMPLATE_HEADERS,
    TRUCK_SEPARATORS,
    YES_VALUES,
)

# Decision T4: Fuel's generic helpers, imported until they move to a shared module.
from app.services.fuel.import_service import (  # noqa: F401  (MAX_BYTES is re-exported)
    MAX_BYTES,
    Resolver,
    _canonical,
    _norm_header,
    _norm_value,
    parse_datetime,
    parse_number,
    parse_time,
    read_table,
)

DATE_FORMATS = ("DD.MM.YYYY", "YYYY-MM-DD", "MM/DD/YYYY")

# "calendar": the date column is the calendar day of each time.
# "shift": the date column is the shift date, so a night-shift time after
# midnight belongs to the next calendar day.
DATE_BASES = ("calendar", "shift")

# A trip or delay this close to one already recorded is the same one.
SAME_RECORD_SECONDS = 60

# Longest believable trip (load to dump), and the longest span an end
# time before its start may roll over midnight.
MAX_TRIP = timedelta(hours=6)
MIDNIGHT_ROLL = timedelta(hours=12)


# ------------------------------------------------------------
# Matching columns
# ------------------------------------------------------------

def suggest_mapping(dataset: str, columns: list[str]) -> dict[str, Optional[int]]:
    """field -> column index. Exact header names first, then partial ones."""

    fields = FIELDS[dataset]
    headers = [_norm_header(c) for c in columns]
    names = {key: tuple(_norm_header(n) for n in aliases) for key, (_req, aliases) in fields.items()}
    mapping: dict[str, Optional[int]] = {key: None for key in fields}
    used: set[int] = set()

    for key in fields:
        hit = next((i for i, h in enumerate(headers) if i not in used and h in names[key]), None)
        if hit is not None:
            mapping[key] = hit
            used.add(hit)

    for key in fields:
        if mapping[key] is not None:
            continue
        for name in sorted(names[key], key=len, reverse=True):
            if len(name) < 3:
                continue
            hit = next((i for i, h in enumerate(headers) if i not in used and name in h), None)
            if hit is not None:
                mapping[key] = hit
                used.add(hit)
                break
    return mapping


# ------------------------------------------------------------
# Matching names in the file to our IDs
# ------------------------------------------------------------

def _resolvers(db: Session, tenant: dict) -> dict[str, Resolver]:
    equipment = db.query(Equipment).filter_by(**scope(tenant), is_active=True).all()
    points = db.query(DispatchPoint).filter_by(**scope(tenant)).all()
    materials = db.query(DispatchMaterial).filter_by(**scope(tenant), is_active=True).all()
    reasons = (
        db.query(DispatchDelayReason)
        .filter_by(**scope(tenant), is_active=True)
        .filter(DispatchDelayReason.is_computed.is_(False))
        .all()
    )
    aliases = db.query(DispatchImportAlias).filter_by(**scope(tenant)).all()

    def build(kind: str, rows, names) -> Resolver:
        by_code: dict[str, int] = {}
        by_canonical: dict[str, int] = {}
        for row in rows:
            for name in names(row):
                if name:
                    by_code.setdefault(_norm_value(name), row.id)
                    by_canonical.setdefault(_canonical(name), row.id)
        return Resolver(
            kind=kind,
            by_code=by_code,
            by_canonical=by_canonical,
            aliases={a.raw_value: a.target_id for a in aliases if a.kind == kind},
            labels={row.id: names(row)[0] for row in rows},
        )

    return {
        "equipment": build("equipment", equipment, lambda r: (r.code,)),
        "point": build("point", points, lambda r: (r.code, r.name)),
        "material": build("material", materials, lambda r: (r.code, r.name, getattr(r, "name_en", None))),
        "reason": build("reason", reasons, lambda r: (r.code, r.name, getattr(r, "name_en", None))),
    }


def save_aliases(db: Session, tenant: dict, matches: list[dict]) -> int:
    valid = {
        "equipment": {r[0] for r in db.query(Equipment.id).filter_by(**scope(tenant)).all()},
        "point": {r[0] for r in db.query(DispatchPoint.id).filter_by(**scope(tenant)).all()},
        "material": {r[0] for r in db.query(DispatchMaterial.id).filter_by(**scope(tenant)).all()},
        "reason": {r[0] for r in db.query(DispatchDelayReason.id).filter_by(**scope(tenant)).all()},
    }
    saved = 0
    for match in matches:
        kind, raw, target = match.get("kind"), _norm_value(match.get("value", "")), match.get("target_id")
        if kind not in ALIAS_KINDS or not raw or target not in valid[kind]:
            raise error("alias_invalid", f"Cannot match '{match.get('value')}'")
        row = db.query(DispatchImportAlias).filter_by(**scope(tenant), kind=kind, raw_value=raw[:120]).first()
        if row is None:
            db.add(DispatchImportAlias(**scope(tenant), kind=kind, raw_value=raw[:120], target_id=target))
        else:
            row.target_id = target
        saved += 1
    db.commit()
    return saved


# ------------------------------------------------------------
# Batches
# ------------------------------------------------------------

def _default_options(dataset: str) -> dict:
    options = {"date_format": "DD.MM.YYYY"}
    if dataset == "plan":
        options["shift_id"] = None
    else:
        options["date_basis"] = "calendar"
    return options


def _clean_options(db: Session, tenant: dict, dataset: str, options: dict) -> dict:
    cleaned = _default_options(dataset)
    date_format = options.get("date_format", cleaned["date_format"])
    if date_format not in DATE_FORMATS:
        raise error("options_invalid", "Unknown date format")
    cleaned["date_format"] = date_format
    if dataset == "plan":
        shift_id = options.get("shift_id")
        if shift_id not in (None, ""):
            try:
                shift_id = int(shift_id)
            except (TypeError, ValueError):
                raise error("options_invalid", "Unknown shift")
            shift_service.get_shift(db, tenant, shift_id)
            cleaned["shift_id"] = shift_id
    else:
        basis = options.get("date_basis", "calendar")
        if basis not in DATE_BASES:
            raise error("options_invalid", "Unknown date basis")
        cleaned["date_basis"] = basis
    return cleaned


def create_batch(
    db: Session,
    tenant: dict,
    dataset: str,
    filename: str,
    raw: bytes,
    user,
    options: Optional[dict] = None,
) -> DispatchImportBatch:
    if dataset not in IMPORT_DATASETS:
        raise error("dataset_unknown", "Choose plan, trips or delays")
    columns, rows = read_table(filename, raw)
    batch = DispatchImportBatch(
        **scope(tenant),
        dataset=dataset,
        filename=(filename or "upload")[:255],
        status="draft",
        columns=columns,
        rows=rows,
        mapping=suggest_mapping(dataset, columns),
        options=_clean_options(db, tenant, dataset, options or {}),
        created_by_user_id=getattr(user, "id", None),
        created_by_name=user_name(user),
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return batch


def get_batch(db: Session, tenant: dict, batch_id: int) -> DispatchImportBatch:
    batch = db.query(DispatchImportBatch).filter_by(**scope(tenant), id=batch_id).first()
    if batch is None:
        raise error("not_found", "Import not found", status.HTTP_404_NOT_FOUND)
    return batch


def set_mapping(db: Session, tenant: dict, batch: DispatchImportBatch, mapping: dict, options: dict) -> DispatchImportBatch:
    if batch.status != "draft":
        raise error("import_not_draft", "This import has already been run", status.HTTP_409_CONFLICT)
    cleaned = {}
    for key in FIELDS[batch.dataset]:
        index = mapping.get(key)
        if index is not None and (not isinstance(index, int) or not 0 <= index < len(batch.columns)):
            raise error("mapping_invalid", f"Column for '{key}' is not in the file")
        cleaned[key] = index
    batch.mapping = cleaned
    batch.options = _clean_options(db, tenant, batch.dataset, {**(batch.options or {}), **(options or {})})
    db.commit()
    db.refresh(batch)
    return batch


# ------------------------------------------------------------
# Reading cells
# ------------------------------------------------------------

@dataclass
class RowResult:
    index: int
    status: str  # ready | review | error | duplicate
    reasons: list[str]
    values: dict


def _cell(row: list[str], index: Optional[int]) -> str:
    if index is None or index >= len(row):
        return ""
    return str(row[index]).strip()


_LOOKS_LIKE_DATE = re.compile(r"\d{1,4}[./-]\d{1,2}[./-]\d{1,4}|^\d{5}(\.\d+)?$")


class _Clock:
    """Turns the file's date and time cells into UTC moments."""

    def __init__(self, db: Session, tenant: dict, date_format: str, basis: str):
        self.zone = shift_service.zone_for(db, tenant)
        self.date_format = date_format
        self.basis = basis
        self.patterns = (
            db.query(DispatchShiftPattern).filter_by(**scope(tenant), is_active=True).all()
            if basis == "shift" else []
        )

    def _day(self, text: str) -> Optional[date]:
        if not text:
            return None
        return parse_datetime(text, self.date_format).date()

    def moment(self, date_text: str, time_text: str) -> datetime:
        """A time cell alone, or a date cell plus a time cell. Raises ValueError with a code."""

        if not time_text:
            raise ValueError("missing_time")
        day = self._day(date_text)
        try:
            clock = parse_time(time_text)
            full = None
        except ValueError:
            # The cell may hold a whole date and time ("10.11.2026 14:20").
            if not _LOOKS_LIKE_DATE.search(time_text):
                raise ValueError("bad_time")
            full = parse_datetime(time_text, self.date_format)
            clock = None
        if full is not None:
            return as_utc(full, self.zone)
        if day is None:
            raise ValueError("missing_date")
        return self._place(day, clock)

    def _place(self, day: date, clock: time) -> datetime:
        same_day = as_utc(datetime.combine(day, clock), self.zone)
        if self.basis != "shift":
            return same_day
        next_day = as_utc(datetime.combine(day + timedelta(days=1), clock), self.zone)
        for pattern in self.patterns:
            start, end = rules.shift_window(day, pattern.start_time, pattern.end_time, self.zone)
            for candidate in (same_day, next_day):
                if start <= candidate < end:
                    return candidate
        return same_day


def _existing_shift(db: Session, tenant: dict, moment: datetime) -> Optional[DispatchShift]:
    """The shift covering a moment if it exists already. Never creates one."""

    return (
        db.query(DispatchShift)
        .filter_by(**scope(tenant))
        .filter(DispatchShift.starts_at <= moment, DispatchShift.ends_at > moment)
        .first()
    )


def _covered(db: Session, tenant: dict, moment: datetime, zone) -> bool:
    """Is a moment inside an existing shift, or one the patterns would create?"""

    if _existing_shift(db, tenant, moment) is not None:
        return True
    today = local_date(moment, zone)
    for pattern in db.query(DispatchShiftPattern).filter_by(**scope(tenant), is_active=True).all():
        for day in (today - timedelta(days=1), today):
            start, end = rules.shift_window(day, pattern.start_time, pattern.end_time, zone)
            if start <= moment < end:
                return True
    return False


def _equipment_with_role(db: Session, resolver: Resolver, raw: str, role: str, what: str, reasons: list[str], cache: dict):
    if not raw:
        reasons.append(f"{what}_missing")
        return None
    unit_id = resolver.resolve(raw)
    if unit_id is None:
        reasons.append(f"{what}_unknown")
        return None
    unit = cache.get(unit_id) or db.get(Equipment, unit_id)
    cache[unit_id] = unit
    if unit.dispatch_role != role:
        reasons.append(f"{what}_role")
        return None
    return unit_id


# ------------------------------------------------------------
# Checking rows
# ------------------------------------------------------------

LINE_KEYS = ("loader", "operator", "checker", "load_point", "material", "dump_point", "planned_trips", "loads_per_hour")


def _check_plan(db: Session, tenant: dict, batch: DispatchImportBatch, resolvers: dict) -> list[RowResult]:
    mapping = batch.mapping or {}
    cache: dict = {}
    results: list[RowResult] = []
    inherited: dict = {}
    seen_trucks: set[int] = set()

    for position, row in enumerate(batch.rows):
        reasons: list[str] = []
        loader_row = bool(_cell(row, mapping.get("loader")))
        if loader_row:
            inherited = {key: _cell(row, mapping.get(key)) for key in LINE_KEYS}
        # A blank loader cell continues the loader above (merged cells).
        source = {key: _cell(row, mapping.get(key)) or inherited.get(key, "") for key in LINE_KEYS}
        note = _cell(row, mapping.get("note"))
        uncertain = _cell(row, mapping.get("uncertain")).lower() in YES_VALUES

        values: dict = {
            "operator_name": source["operator"] or None,
            "checker_name": source["checker"] or None,
            # The note belongs to the truck when it is marked uncertain.
            "line_note": (note or None) if loader_row and not uncertain else None,
        }
        values["loader_equipment_id"] = _equipment_with_role(
            db, resolvers["equipment"], source["loader"], "load", "loader", reasons, cache
        )
        for key, kind, target in (("load_point", "point", "load_point_id"), ("dump_point", "point", "dump_point_id"),
                                  ("material", "material", "material_id")):
            raw = source[key]
            values[target] = resolvers[kind].resolve(raw) if raw else None
            if raw and values[target] is None:
                reasons.append(f"{key}_unknown")
        try:
            trips = parse_number(source["planned_trips"])
            values["planned_trips"] = int(trips) if trips is not None else None
            if trips is not None and (trips < 0 or trips != int(trips) or trips > 5000):
                reasons.append("bad_number")
            rate = parse_number(source["loads_per_hour"])
            values["planned_loads_per_hour"] = float(rate) if rate is not None else None
            if rate is not None and not 0 < rate <= 200:
                reasons.append("bad_number")
        except ValueError as exc:
            reasons.append(str(exc))

        truck_names = [t.strip() for t in re.split(TRUCK_SEPARATORS, _cell(row, mapping.get("truck"))) if t.strip()]
        drivers = [n.strip() for n in re.split(DRIVER_SEPARATORS, _cell(row, mapping.get("driver"))) if n.strip()]
        trucks = []
        if not truck_names:
            reasons.append("truck_missing")
        for index, name in enumerate(truck_names):
            truck_id = _equipment_with_role(db, resolvers["equipment"], name, "haul", "truck", reasons, cache)
            if truck_id is None:
                continue
            if truck_id in seen_trucks:
                reasons.append("truck_twice")
                continue
            seen_trucks.add(truck_id)
            trucks.append({
                "truck_equipment_id": truck_id,
                "driver_name": drivers[index] if index < len(drivers) else None,
                "uncertain": uncertain,
                "uncertain_note": (note or None) if uncertain else None,
            })
        values["trucks"] = trucks
        results.append(RowResult(position, "error" if reasons else "ready", reasons, values))
    return results


def _route_between(db: Session, tenant: dict, load_point_id: Optional[int], dump_point_id: Optional[int]) -> Optional[int]:
    """The route from a load point to a dump point, when Setup has exactly one."""

    if load_point_id is None or dump_point_id is None:
        return None
    routes = (
        db.query(DispatchRoute.id)
        .filter_by(**scope(tenant), from_point_id=load_point_id, to_point_id=dump_point_id, is_active=True)
        .all()
    )
    return routes[0][0] if len(routes) == 1 else None


def _plan_body(db: Session, tenant: dict, results: list[RowResult]) -> PlanUpdate:
    """Group the checked rows into plan lines, one per loading unit."""

    lines: dict[int, dict] = {}
    for result in results:
        if result.status not in ("ready", "review"):
            continue
        v = result.values
        line = lines.get(v["loader_equipment_id"])
        if line is None:
            line = lines[v["loader_equipment_id"]] = {
                "loader_equipment_id": v["loader_equipment_id"],
                "operator_name": v["operator_name"],
                "checker_name": v["checker_name"],
                "load_point_id": v["load_point_id"],
                "material_id": v["material_id"],
                "dump_point_id": v["dump_point_id"],
                "route_id": _route_between(db, tenant, v["load_point_id"], v["dump_point_id"]),
                "planned_trips": v["planned_trips"],
                "planned_loads_per_hour": v["planned_loads_per_hour"],
                "note": v["line_note"],
                "trucks": [],
            }
        line["trucks"].extend(v["trucks"])
    return PlanUpdate.model_validate({"loaders": list(lines.values()), "items": []})


def _check_trips(db: Session, tenant: dict, batch: DispatchImportBatch, resolvers: dict, now: datetime) -> list[RowResult]:
    mapping = batch.mapping or {}
    options = batch.options or {}
    clock = _Clock(db, tenant, options.get("date_format", "DD.MM.YYYY"), options.get("date_basis", "calendar"))
    cache: dict = {}
    results: list[RowResult] = []

    for position, row in enumerate(batch.rows):
        reasons: list[str] = []
        values: dict = {}
        date_text = _cell(row, mapping.get("date"))
        try:
            values["loaded_at"] = clock.moment(date_text, _cell(row, mapping.get("loaded_at")))
            if values["loaded_at"] > now + timedelta(minutes=5):
                reasons.append("in_future")
            elif not _covered(db, tenant, values["loaded_at"], clock.zone):
                reasons.append("no_shift")
        except ValueError as exc:
            reasons.append(str(exc))
        dumped_text = _cell(row, mapping.get("dumped_at"))
        values["dumped_at"] = None
        if dumped_text:
            try:
                dumped = clock.moment(date_text, dumped_text)
                rolled = False
                if "loaded_at" in values and dumped < values["loaded_at"]:
                    # A dump time past midnight with the load's date.
                    dumped += timedelta(days=1)
                    rolled = True
                if "loaded_at" in values and dumped - values["loaded_at"] > MAX_TRIP:
                    reasons.append("dump_before_load" if rolled else "dump_too_late")
                values["dumped_at"] = dumped
            except ValueError as exc:
                reasons.append(str(exc))

        values["truck_equipment_id"] = _equipment_with_role(
            db, resolvers["equipment"], _cell(row, mapping.get("truck")), "haul", "truck", reasons, cache
        )
        values["loader_equipment_id"] = _equipment_with_role(
            db, resolvers["equipment"], _cell(row, mapping.get("loader")), "load", "loader", reasons, cache
        )
        material_raw = _cell(row, mapping.get("material"))
        values["material_id"] = resolvers["material"].resolve(material_raw) if material_raw else None
        if material_raw and values["material_id"] is None:
            reasons.append("material_unknown")
        dump_raw = _cell(row, mapping.get("dump_point"))
        values["dump_point_id"] = resolvers["point"].resolve(dump_raw) if dump_raw else None
        if dump_raw and values["dump_point_id"] is None:
            reasons.append("dump_point_unknown")
        values["driver_name"] = _cell(row, mapping.get("driver")) or None
        values["note"] = _cell(row, mapping.get("note")) or None

        if not reasons and values["material_id"] is None:
            # The plan line gives the material when the file has none.
            shift = _existing_shift(db, tenant, values["loaded_at"])
            line = plan_service.line_for(db, tenant, shift.id, values["loader_equipment_id"]) if shift else None
            if line is None or line.material_id is None:
                reasons.append("material_missing")
        results.append(RowResult(position, "error" if reasons else "ready", reasons, values))

    # Same truck at the same time: in the file twice, or already recorded.
    seen: dict[int, list[datetime]] = {}
    window = timedelta(seconds=SAME_RECORD_SECONDS)
    for result in results:
        if result.status != "ready":
            continue
        v = result.values
        earlier = seen.setdefault(v["truck_equipment_id"], [])
        if any(abs(moment - v["loaded_at"]) < window for moment in earlier):
            result.status, result.reasons = "duplicate", ["duplicate_in_file"]
            continue
        earlier.append(v["loaded_at"])
        twin = (
            db.query(DispatchTrip.id)
            .filter_by(**scope(tenant), truck_equipment_id=v["truck_equipment_id"])
            .filter(
                DispatchTrip.status != "void",
                DispatchTrip.loaded_at > v["loaded_at"] - window,
                DispatchTrip.loaded_at < v["loaded_at"] + window,
            )
            .first()
        )
        if twin is not None:
            result.status, result.reasons = "duplicate", ["duplicate_existing"]
            continue
        # Known before importing; the other checks run as each trip is saved.
        truck = cache[v["truck_equipment_id"]]
        material_id = v["material_id"]
        if material_id is None:
            shift = _existing_shift(db, tenant, v["loaded_at"])
            line = plan_service.line_for(db, tenant, shift.id, v["loader_equipment_id"])
            material_id = line.material_id
        factor = setup_service.factor_for(db, tenant, material_id, truck.model, local_date(v["loaded_at"], clock.zone)) if truck.model else None
        # Imported with blank tonnes and the no_load_factor flag, never 0.
        v["no_load_factor"] = factor is None
    return results


def _check_delays(db: Session, tenant: dict, batch: DispatchImportBatch, resolvers: dict, now: datetime, user) -> list[RowResult]:
    mapping = batch.mapping or {}
    options = batch.options or {}
    clock = _Clock(db, tenant, options.get("date_format", "DD.MM.YYYY"), options.get("date_basis", "calendar"))
    reason_rows = {r.id: r for r in db.query(DispatchDelayReason).filter_by(**scope(tenant)).all()}
    results: list[RowResult] = []

    for position, row in enumerate(batch.rows):
        reasons: list[str] = []
        values: dict = {}
        date_text = _cell(row, mapping.get("date"))
        try:
            values["started_at"] = clock.moment(date_text, _cell(row, mapping.get("started_at")))
            if values["started_at"] > now + timedelta(minutes=5):
                reasons.append("in_future")
            elif not _covered(db, tenant, values["started_at"], clock.zone):
                reasons.append("no_shift")
        except ValueError as exc:
            reasons.append(str(exc))
        values["ended_at"] = None
        ended_text = _cell(row, mapping.get("ended_at"))
        if ended_text:
            try:
                ended = clock.moment(date_text, ended_text)
                if "started_at" in values and ended < values["started_at"]:
                    # Ends after midnight; a longer gap is a typing mistake.
                    ended += timedelta(days=1)
                    if ended - values["started_at"] > MIDNIGHT_ROLL:
                        reasons.append("delay_end_before_start")
                values["ended_at"] = ended
            except ValueError as exc:
                reasons.append(str(exc))

        equipment_raw = _cell(row, mapping.get("equipment"))
        values["equipment_id"] = resolvers["equipment"].resolve(equipment_raw) if equipment_raw else None
        if values["equipment_id"] is None:
            reasons.append("equipment_unknown" if equipment_raw else "equipment_missing")
        reason_raw = _cell(row, mapping.get("reason"))
        values["reason_id"] = resolvers["reason"].resolve(reason_raw) if reason_raw else None
        if values["reason_id"] is None:
            reasons.append("reason_unknown" if reason_raw else "reason_missing")
        values["note"] = _cell(row, mapping.get("note")) or None
        reason = reason_rows.get(values["reason_id"])
        if reason is not None:
            if reason.note_required and not values["note"]:
                reasons.append("note_required")
            if not delay_service._may_record(reason, user):
                reasons.append("reason_not_allowed")
        results.append(RowResult(position, "error" if reasons else "ready", reasons, values))

    window = timedelta(seconds=SAME_RECORD_SECONDS)
    seen: dict[tuple[int, int], list[datetime]] = {}
    for result in results:
        if result.status != "ready":
            continue
        v = result.values
        key = (v["equipment_id"], v["reason_id"])
        earlier = seen.setdefault(key, [])
        if any(abs(moment - v["started_at"]) < window for moment in earlier):
            result.status, result.reasons = "duplicate", ["duplicate_in_file"]
            continue
        earlier.append(v["started_at"])
        twin = (
            db.query(DispatchDelay.id)
            .filter_by(**scope(tenant), equipment_id=v["equipment_id"], reason_id=v["reason_id"])
            .filter(
                DispatchDelay.status != "void",
                DispatchDelay.started_at > v["started_at"] - window,
                DispatchDelay.started_at < v["started_at"] + window,
            )
            .first()
        )
        if twin is not None:
            result.status, result.reasons = "duplicate", ["duplicate_existing"]
    return results


def check_rows(db: Session, tenant: dict, batch: DispatchImportBatch, now: datetime, user) -> tuple[list[RowResult], dict]:
    mapping = batch.mapping or {}
    fields = FIELDS[batch.dataset]
    resolvers = _resolvers(db, tenant)
    missing_columns = [key for key, (required, _names) in fields.items() if required and mapping.get(key) is None]
    options = batch.options or {}

    if missing_columns:
        results = [RowResult(i, "error", ["column_missing"], {}) for i in range(len(batch.rows))]
    elif batch.dataset == "plan":
        results = _check_plan(db, tenant, batch, resolvers)
    elif batch.dataset == "trips":
        results = _check_trips(db, tenant, batch, resolvers, now)
    else:
        results = _check_delays(db, tenant, batch, resolvers, now, user)

    # "review" is kept for the page: the trip and delay checks that send a
    # record to review run as each one is saved, and the import result
    # reports them as needs_review.
    counts = {key: sum(1 for r in results if r.status == key) for key in ("ready", "review", "error", "duplicate")}
    summary = {
        "rows": len(results),
        **counts,
        "no_load_factor": sum(1 for r in results if r.status == "ready" and r.values.get("no_load_factor")),
        "missing_columns": missing_columns,
        "unknown": {
            kind: sorted(resolver.unknown.values(), key=lambda u: -u["rows"])
            for kind, resolver in resolvers.items()
            if resolver.unknown
        },
        "errors": [
            {"row": r.index + 2, "reasons": r.reasons}  # +2: header row and 1-based numbering
            for r in results
            if r.status == "error"
        ][:100],
    }
    if batch.dataset == "plan":
        summary["shift_id"] = options.get("shift_id")
        if options.get("shift_id") is None:
            summary["missing_options"] = ["shift_id"]
        ready = [r for r in results if r.status in ("ready", "review")]
        summary["loaders"] = len({r.values["loader_equipment_id"] for r in ready})
        summary["trucks"] = sum(len(r.values["trucks"]) for r in ready)
        latest = plan_service.latest_plan(db, tenant, options["shift_id"]) if options.get("shift_id") else None
        summary["plan_status"] = latest.status if latest else None
    else:
        key = "loaded_at" if batch.dataset == "trips" else "started_at"
        zone = shift_service.zone_for(db, tenant)
        dated = [r.values[key] for r in results if r.status in ("ready", "review") and key in r.values]
        summary["date_from"] = local_date(min(dated), zone).isoformat() if dated else None
        summary["date_to"] = local_date(max(dated), zone).isoformat() if dated else None
    return results, summary


def validate(db: Session, tenant: dict, batch: DispatchImportBatch, now: datetime, user) -> dict:
    _results, summary = check_rows(db, tenant, batch, now, user)
    batch.summary = summary
    db.commit()
    return summary


# ------------------------------------------------------------
# Import and undo
# ------------------------------------------------------------

def _plan_lines_snapshot(db: Session, tenant: dict, plan: DispatchShiftPlan) -> dict:
    data = plan_service.serialize(db, tenant, plan)
    return {
        "loaders": [
            {key: line[key] for key in line if key != "id"}
            for line in data["loaders"]
        ],
        "items": [
            {key: item[key] for key in item if key != "id"}
            for item in data["items"]
        ],
        "note": data["note"],
    }


def _commit_plan(db: Session, tenant: dict, batch: DispatchImportBatch, results: list[RowResult], now: datetime) -> dict:
    shift_id = (batch.options or {}).get("shift_id")
    if shift_id is None:
        raise error("shift_required", "Choose the shift this plan is for")
    body = _plan_body(db, tenant, results)
    if not body.loaders:
        raise error("plan_empty", "No rows could be imported")

    latest = plan_service.latest_plan(db, tenant, shift_id)
    if latest is None:
        plan = plan_service.create_draft(db, tenant, shift_id, now)
    elif latest.status == "published":
        # Reopen: the published plan stays in force until this draft is published.
        plan = plan_service.reopen(db, tenant, latest.id, now)
    else:
        plan = latest
    before = _plan_lines_snapshot(db, tenant, plan)
    # Planned delays and notes already on the draft are kept.
    body.items = PlanUpdate.model_validate({"items": before["items"]}).items
    body.note = plan.note
    plan_service.save_draft(db, tenant, plan.id, body, now)
    return {"plan_id": plan.id, "plan_version": plan.version, "before": before}


def commit(db: Session, tenant: dict, batch: DispatchImportBatch, user, now: datetime) -> dict:
    if batch.status != "draft":
        raise error("import_not_draft", "This import has already been run", status.HTTP_409_CONFLICT)
    results, summary = check_rows(db, tenant, batch, now, user)
    if summary["missing_columns"]:
        raise error("column_missing", "Match every required column first")

    imported = 0
    review = 0
    records: dict = {}
    if batch.dataset == "plan":
        records = _commit_plan(db, tenant, batch, results, now)
        imported = sum(1 for r in results if r.status in ("ready", "review"))
    elif batch.dataset == "trips":
        trip_ids = []
        for result in results:
            if result.status not in ("ready", "review"):
                continue
            v = result.values
            trip = trip_service.add_trip(
                db, tenant, truck_id=v["truck_equipment_id"], loader_id=v["loader_equipment_id"],
                loaded_at=v["loaded_at"], source="excel", user=user, now=now, material_id=v["material_id"],
                dump_point_id=v["dump_point_id"], driver_name=v["driver_name"], note=v["note"],
            )
            trip.import_batch_id = batch.id
            if v["dumped_at"] is not None:
                trip.dumped_at = v["dumped_at"]
                trip.closed_by = "dump"
                trip.lifecycle = "closed"
            trip_ids.append(trip.id)
            imported += 1
        db.flush()
        review = (
            db.query(DispatchTrip.id).filter(DispatchTrip.id.in_(trip_ids), DispatchTrip.status == "needs_review").count()
            if trip_ids else 0
        )
        records = {"trip_ids": trip_ids}
    else:
        delay_ids = []
        for result in results:
            if result.status not in ("ready", "review"):
                continue
            v = result.values
            rows = delay_service.start_delay(
                db, tenant, equipment_ids=[v["equipment_id"]], reason_id=v["reason_id"], started_at=v["started_at"],
                ended_at=v["ended_at"], note=v["note"], source="excel", user=user,
            )
            delay_ids.extend(r.id for r in rows)
            imported += 1
        db.flush()
        review = (
            db.query(DispatchDelay.id).filter(DispatchDelay.id.in_(delay_ids), DispatchDelay.status == "needs_review").count()
            if delay_ids else 0
        )
        records = {"delay_ids": delay_ids}

    summary["imported"] = imported
    summary["needs_review"] = review
    batch.summary = summary
    batch.records = records
    batch.status = "imported"
    batch.imported_at = now
    db.commit()
    db.refresh(batch)
    return summary


UNDO_REASON = "Import undone"


def undo(db: Session, tenant: dict, batch: DispatchImportBatch, user, now: datetime) -> int:
    if batch.status != "imported":
        raise error("import_not_imported", "Only a finished import can be undone", status.HTTP_409_CONFLICT)
    records = batch.records or {}
    count = 0
    if batch.dataset == "plan":
        plan = plan_service.get_plan(db, tenant, records["plan_id"])
        if plan.status != "draft":
            raise error("plan_not_draft", "The imported plan was published; reopen it and change it instead",
                        status.HTTP_409_CONFLICT)
        before = records.get("before") or {"loaders": [], "items": []}
        plan_service.save_draft(db, tenant, plan.id, PlanUpdate.model_validate(before), now)
        count = 1
    elif batch.dataset == "trips":
        for trip_id in records.get("trip_ids", []):
            trip = db.query(DispatchTrip).filter_by(**scope(tenant), id=trip_id).first()
            if trip is not None and trip.status != "void":
                trip_service.void_trip(db, tenant, trip, UNDO_REASON, user, channel="import_undo")
                count += 1
    else:
        for delay_id in records.get("delay_ids", []):
            row = db.query(DispatchDelay).filter_by(**scope(tenant), id=delay_id).first()
            if row is not None and row.status != "void":
                delay_service.correct_delay(
                    db, tenant, row.id, DelayCorrection(reason=UNDO_REASON, void=True), user, channel="import_undo"
                )
                count += 1
    batch.status = "undone"
    batch.undone_at = now
    batch.undone_by_name = user_name(user)
    db.commit()
    return count


def list_batches(db: Session, tenant: dict, limit: int = 30) -> list[DispatchImportBatch]:
    return (
        db.query(DispatchImportBatch)
        .filter_by(**scope(tenant))
        .filter(DispatchImportBatch.status != "draft")
        .order_by(DispatchImportBatch.created_at.desc(), DispatchImportBatch.id.desc())
        .limit(limit)
        .all()
    )


def template_bytes(dataset: str) -> bytes:
    if dataset not in IMPORT_DATASETS:
        raise error("dataset_unknown", "Choose plan, trips or delays")
    book = Workbook()
    sheet = book.active
    sheet.title = SHEET_TITLES[dataset]
    sheet.append(TEMPLATE_HEADERS[dataset])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for example in TEMPLATE_EXAMPLES[dataset]:
        sheet.append(example)
    for column in sheet.columns:
        sheet.column_dimensions[column[0].column_letter].width = 18
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def serialize_batch(batch: DispatchImportBatch, include_columns: bool = False) -> dict:
    out = {
        "id": batch.id,
        "dataset": batch.dataset,
        "filename": batch.filename,
        "status": batch.status,
        "rows": len(batch.rows or []),
        "mapping": batch.mapping,
        "options": batch.options,
        "summary": batch.summary,
        "records": {key: value for key, value in (batch.records or {}).items() if key != "before"},
        "created_by_name": batch.created_by_name,
        "created_at": iso(batch.created_at),
        "imported_at": iso(batch.imported_at),
        "undone_at": iso(batch.undone_at),
        "undone_by_name": batch.undone_by_name,
    }
    if include_columns:
        out["columns"] = batch.columns
        out["samples"] = [
            [row[i] if i < len(row) else "" for row in (batch.rows or [])[:3]]
            for i in range(len(batch.columns))
        ]
        out["fields"] = [{"key": key, "required": required} for key, (required, _names) in FIELDS[batch.dataset].items()]
    return out
