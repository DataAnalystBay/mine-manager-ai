"""
Excel / CSV import (Target Design board 07).

Steps: upload -> match columns -> check rows -> import.

* Nothing is written until every row has been checked.
* Fills go through the same rules as the phone (validation.check_fill);
  a rule flag imports the row as "needs review", a blocked row is not
  imported, and a row that repeats an existing fill is skipped.
* Names used in the customer's file ("MT86-4", "Tank 1") are matched to
  our IDs once and remembered for next time.
* An import can be undone as a whole; undone records are voided, never
  deleted, and the undo is written to the audit log by the router.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Optional

import pandas as pd
from fastapi import HTTPException
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.models.equipment import Equipment
from app.models.fuel import (
    FuelImportAlias,
    FuelImportBatch,
    FuelTank,
    FuelTankDip,
    FuelTransaction,
)
from app.services.fuel import validation as rules
from app.services.fuel.calibration import CalibrationError, dip_to_litres
from app.services.fuel.common import as_utc, site_zone, user_name
from app.services.fuel.setup_service import current_chart, get_settings

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20_000
DATASETS = ("fills", "deliveries", "dips")
DATE_FORMATS = ("DD.MM.YYYY", "YYYY-MM-DD", "MM/DD/YYYY")
UNITS = ("litres", "m3")

# field -> (required, header names in Mongolian / English)
FIELDS: dict[str, dict[str, tuple[bool, tuple[str, ...]]]] = {
    "fills": {
        "date": (True, ("огноо", "date", "өдөр", "day", "огноо цаг", "datetime")),
        "time": (False, ("цаг", "time", "олгосон цаг")),
        "equipment": (True, ("техник", "equipment", "unit", "машин", "техникийн дугаар", "unit id", "equipment id")),
        "litres": (True, ("литр", "litres", "liters", "litre", "liter", "л", "quantity", "хэмжээ")),
        "hour_meter": (False, ("мото цаг", "мц", "hour meter", "hours", "engine hours", "smu", "мотоцаг")),
        "odometer": (False, ("гүйлт", "км", "odometer", "km", "mileage")),
        "tank": (True, ("сав", "tank", "source tank", "савны дугаар")),
        "attendant": (False, ("түлшчин", "олгогч", "attendant", "түлш олгогч")),
        "operator": (False, ("жолооч", "operator", "driver")),
        "note": (False, ("тэмдэглэл", "note", "comment", "тайлбар")),
    },
    "deliveries": {
        "date": (True, ("огноо", "date", "өдөр")),
        "time": (False, ("цаг", "time")),
        "tank": (True, ("сав", "tank")),
        "supplier": (True, ("нийлүүлэгч", "supplier", "vendor")),
        "reference": (True, ("нэхэмжлэх", "баримт", "invoice", "reference", "дугаар")),
        "invoiced_l": (True, ("нэхэмжилсэн литр", "нэхэмжилсэн", "invoiced", "invoiced litres", "invoice litres")),
        "received_l": (True, ("хүлээн авсан литр", "хүлээн авсан", "received", "received litres")),
        "vehicle_plate": (False, ("машины дугаар", "улсын дугаар", "plate", "truck", "vehicle")),
        "driver": (False, ("жолооч", "driver")),
        "note": (False, ("тэмдэглэл", "note", "comment")),
    },
    "dips": {
        "date": (True, ("огноо", "date", "өдөр")),
        "time": (False, ("цаг", "time")),
        "tank": (True, ("сав", "tank")),
        "dip_cm": (False, ("см", "cm", "dip", "хэмжилт см", "dip cm")),
        "litres": (False, ("литр", "litres", "liters", "л")),
        "note": (False, ("тэмдэглэл", "note", "comment")),
    },
}

TEMPLATE_HEADERS = {
    "fills": ["Огноо", "Цаг", "Техник", "Литр", "Мото цаг", "Сав", "Түлшчин", "Жолооч", "Тэмдэглэл"],
    "deliveries": ["Огноо", "Цаг", "Сав", "Нийлүүлэгч", "Нэхэмжлэх", "Нэхэмжилсэн литр", "Хүлээн авсан литр", "Машины дугаар", "Жолооч"],
    "dips": ["Огноо", "Цаг", "Сав", "См", "Литр", "Тэмдэглэл"],
}
TEMPLATE_EXAMPLE = {
    "fills": ["10.11.2026", "09:42", "MT86-01", "405", "6399.6", "Сав-02", "Д.Ганаа", "", ""],
    "deliveries": ["13.11.2026", "10:20", "Сав-01", "Нийлүүлэгч А", "INV-0933", "18000", "17840", "23-45 УБА", "Б.Бат"],
    "dips": ["10.11.2026", "07:00", "Сав-01", "186.4", "", ""],
}


def _error(code: str, message: str, status_code: int = 422) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


# ------------------------------------------------------------
# Reading files and matching columns
# ------------------------------------------------------------

def _norm_header(value: str) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"\(.*?\)", " ", text)
    text = re.sub(r"[_:;/\\.]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def read_table(filename: str, raw: bytes) -> tuple[list[str], list[list[str]]]:
    if len(raw) > MAX_BYTES:
        raise _error("file_too_large", "The file is larger than 5 MB", 413)
    name = (filename or "").lower()

    try:
        if name.endswith(".xlsx"):
            frame = pd.read_excel(io.BytesIO(raw), dtype=str, keep_default_na=False, engine="openpyxl")
        elif name.endswith(".csv") or name.endswith(".txt"):
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("cp1251")
            try:
                delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",;\t").delimiter
            except csv.Error:
                delimiter = ","
            frame = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, sep=delimiter)
        else:
            raise _error("file_type", "Upload an .xlsx or .csv file (save .xls files as .xlsx first)")
    except HTTPException:
        raise
    except Exception as exc:  # unreadable or damaged file
        raise _error("file_unreadable", "The file could not be read") from exc

    frame = frame.dropna(how="all")
    columns = [str(c).strip() for c in frame.columns]
    rows = [[str(v).strip() for v in record] for record in frame.itertuples(index=False, name=None)]
    rows = [r for r in rows if any(cell for cell in r)]
    if not rows:
        raise _error("file_empty", "The file has no rows")
    if len(rows) > MAX_ROWS:
        raise _error("file_too_many_rows", f"The file has more than {MAX_ROWS:,} rows")
    return columns, rows


def suggest_mapping(dataset: str, columns: list[str]) -> dict[str, Optional[int]]:
    """field -> column index. Exact header names first, then partial ones."""

    fields = FIELDS[dataset]
    normalised = [_norm_header(c) for c in columns]
    mapping: dict[str, Optional[int]] = {key: None for key in fields}
    used: set[int] = set()

    for key, (_required, names) in fields.items():
        for index, header in enumerate(normalised):
            if index not in used and header in names:
                mapping[key] = index
                used.add(index)
                break

    for key, (_required, names) in fields.items():
        if mapping[key] is not None:
            continue
        for name in sorted(names, key=len, reverse=True):
            if len(name) < 3:
                continue
            hit = next((i for i, h in enumerate(normalised) if i not in used and name in h), None)
            if hit is not None:
                mapping[key] = hit
                used.add(hit)
                break
    return mapping


# ------------------------------------------------------------
# Parsing values
# ------------------------------------------------------------

def parse_number(value: str) -> Optional[Decimal]:
    text = str(value or "").strip().replace(" ", "").replace(" ", "")
    if text == "" or text == "-":
        return None
    if "," in text and "." in text:
        text = text.replace(",", "")
    elif text.count(",") == 1:
        text = text.replace(",", ".")
    elif text.count(",") > 1:
        text = text.replace(",", "")
    try:
        return Decimal(text)
    except InvalidOperation:
        raise ValueError("bad_number")


_TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?")


def parse_time(value: str) -> Optional[time]:
    text = str(value or "").strip()
    if not text:
        return None
    match = _TIME_RE.match(text)
    if match:
        return time(int(match.group(1)) % 24, int(match.group(2)), int(match.group(3) or 0))
    try:
        fraction = float(text)  # Excel time as a fraction of a day
    except ValueError:
        raise ValueError("bad_time")
    if 0 <= fraction < 1:
        seconds = round(fraction * 86400)
        return time(seconds // 3600 % 24, seconds % 3600 // 60, seconds % 60)
    raise ValueError("bad_time")


def parse_datetime(value: str, date_format: str) -> datetime:
    text = str(value or "").strip()
    if not text:
        raise ValueError("missing_date")

    # Excel date cells come back as ISO text; Excel serial numbers as digits.
    iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?", text)
    if iso:
        y, m, d = int(iso.group(1)), int(iso.group(2)), int(iso.group(3))
        hh, mm, ss = int(iso.group(4) or 0), int(iso.group(5) or 0), int(iso.group(6) or 0)
        return datetime(y, m, d, hh, mm, ss)

    try:
        serial = float(text)
        if 20000 < serial < 80000:
            return datetime(1899, 12, 30) + timedelta(days=serial)
    except ValueError:
        pass

    parts = re.split(r"\s+", text, maxsplit=1)
    day_text, time_text = parts[0], (parts[1] if len(parts) > 1 else "")
    pieces = re.split(r"[./-]", day_text)
    if len(pieces) != 3:
        raise ValueError("bad_date")
    try:
        numbers = [int(p) for p in pieces]
    except ValueError:
        raise ValueError("bad_date")

    if date_format == "YYYY-MM-DD":
        y, m, d = numbers
    elif date_format == "MM/DD/YYYY":
        m, d, y = numbers
    else:
        d, m, y = numbers
    if y < 100:
        y += 2000
    try:
        result = datetime(y, m, d)
    except ValueError:
        raise ValueError("bad_date")
    if time_text:
        moment = parse_time(time_text)
        result = datetime.combine(result.date(), moment)
    return result


# ------------------------------------------------------------
# Matching names in the file to our IDs
# ------------------------------------------------------------

def _canonical(value: str) -> str:
    """'MT86-04', 'mt86 4' and 'MT 86-4' all become 'MT|86|4'."""
    groups = re.findall(r"[^\W\d_]+|\d+", str(value or "").upper())
    return "|".join(str(int(g)) if g.isdigit() else g for g in groups)


def _norm_value(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().upper())


@dataclass
class Resolver:
    kind: str
    by_code: dict[str, int]
    by_canonical: dict[str, int]
    aliases: dict[str, int]
    labels: dict[int, str]
    unknown: dict[str, dict] = field(default_factory=dict)

    def resolve(self, raw: str) -> Optional[int]:
        key = _norm_value(raw)
        if not key:
            return None
        if key in self.aliases:
            return self.aliases[key]
        if key in self.by_code:
            return self.by_code[key]
        entry = self.unknown.setdefault(key, {"value": raw.strip(), "rows": 0, "suggestion": None})
        entry["rows"] += 1
        suggestion = self.by_canonical.get(_canonical(raw))
        if suggestion is not None:
            entry["suggestion"] = {"id": suggestion, "code": self.labels[suggestion]}
        return None


def _resolvers(db: Session, tenant: dict) -> dict[str, Resolver]:
    scope = dict(company_id=tenant["company_id"], mine_id=tenant["mine_id"])
    equipment = db.query(Equipment).filter_by(**scope, is_active=True).all()
    tanks = db.query(FuelTank).filter_by(**scope, is_active=True).all()
    aliases = db.query(FuelImportAlias).filter_by(**scope).all()

    def build(kind, rows):
        return Resolver(
            kind=kind,
            by_code={_norm_value(r.code): r.id for r in rows},
            by_canonical={_canonical(r.code): r.id for r in rows},
            aliases={a.raw_value: a.target_id for a in aliases if a.kind == kind},
            labels={r.id: r.code for r in rows},
        )

    return {"equipment": build("equipment", equipment), "tank": build("tank", tanks)}


def save_aliases(db: Session, tenant: dict, matches: list[dict]) -> int:
    scope = dict(company_id=tenant["company_id"], mine_id=tenant["mine_id"])
    valid = {
        "equipment": {e.id for e in db.query(Equipment).filter_by(**scope).all()},
        "tank": {t.id for t in db.query(FuelTank).filter_by(**scope).all()},
    }
    saved = 0
    for match in matches:
        kind, raw, target = match.get("kind"), _norm_value(match.get("value", "")), match.get("target_id")
        if kind not in valid or not raw or target not in valid[kind]:
            raise _error("alias_invalid", f"Cannot match '{match.get('value')}'")
        row = db.query(FuelImportAlias).filter_by(**scope, kind=kind, raw_value=raw).first()
        if row is None:
            db.add(FuelImportAlias(**scope, kind=kind, raw_value=raw[:120], target_id=target))
        else:
            row.target_id = target
        saved += 1
    db.commit()
    return saved


# ------------------------------------------------------------
# Batches
# ------------------------------------------------------------

def create_batch(db: Session, tenant: dict, dataset: str, filename: str, raw: bytes, user) -> FuelImportBatch:
    if dataset not in DATASETS:
        raise _error("dataset_unknown", "Choose fills, deliveries or dips")
    columns, rows = read_table(filename, raw)
    batch = FuelImportBatch(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        dataset=dataset,
        filename=(filename or "upload")[:255],
        status="draft",
        columns=columns,
        rows=rows,
        mapping=suggest_mapping(dataset, columns),
        options={"date_format": "DD.MM.YYYY", "unit": "litres"},
        created_by_user_id=getattr(user, "id", None),
        created_by_name=user_name(user),
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return batch


def get_batch(db: Session, tenant: dict, batch_id: int) -> FuelImportBatch:
    batch = db.query(FuelImportBatch).filter_by(
        company_id=tenant["company_id"], mine_id=tenant["mine_id"], id=batch_id
    ).first()
    if batch is None:
        raise HTTPException(status_code=404, detail="Import not found")
    return batch


def set_mapping(db: Session, tenant: dict, batch: FuelImportBatch, mapping: dict, options: dict) -> FuelImportBatch:
    if batch.status != "draft":
        raise _error("import_not_draft", "This import has already been run")
    fields = FIELDS[batch.dataset]
    cleaned = {}
    for key in fields:
        index = mapping.get(key)
        if index is not None and (not isinstance(index, int) or not 0 <= index < len(batch.columns)):
            raise _error("mapping_invalid", f"Column for '{key}' is not in the file")
        cleaned[key] = index
    date_format = options.get("date_format", "DD.MM.YYYY")
    unit = options.get("unit", "litres")
    if date_format not in DATE_FORMATS or unit not in UNITS:
        raise _error("options_invalid", "Unknown date format or unit")
    batch.mapping = cleaned
    batch.options = {"date_format": date_format, "unit": unit}
    db.commit()
    db.refresh(batch)
    return batch


# ------------------------------------------------------------
# Checking rows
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
    return row[index]


def _litres(value: Decimal, unit: str) -> Decimal:
    return value * 1000 if unit == "m3" else value


def check_rows(db: Session, tenant: dict, batch: FuelImportBatch, now: datetime) -> tuple[list[RowResult], dict]:
    mapping = batch.mapping or {}
    options = batch.options or {}
    date_format = options.get("date_format", "DD.MM.YYYY")
    unit = options.get("unit", "litres")
    settings = get_settings(db, tenant)
    zone = site_zone(settings.timezone)
    resolvers = _resolvers(db, tenant)
    fields = FIELDS[batch.dataset]

    missing_columns = [key for key, (required, _names) in fields.items() if required and mapping.get(key) is None]
    if batch.dataset == "dips" and mapping.get("dip_cm") is None and mapping.get("litres") is None:
        missing_columns.append("dip_cm")

    results: list[RowResult] = []
    for position, row in enumerate(batch.rows):
        reasons: list[str] = []
        values: dict = {}
        if missing_columns:
            results.append(RowResult(position, "error", ["column_missing"], values))
            continue
        try:
            moment = parse_datetime(_cell(row, mapping.get("date")), date_format)
            time_text = _cell(row, mapping.get("time"))
            if time_text and mapping.get("time") != mapping.get("date"):
                moment = datetime.combine(moment.date(), parse_time(time_text))
            values["occurred_at"] = as_utc(moment, zone)
            if values["occurred_at"] > now + timedelta(minutes=5):
                reasons.append(rules.BLOCK_IN_FUTURE)
        except ValueError as exc:
            reasons.append(str(exc))

        tank_raw = _cell(row, mapping.get("tank"))
        values["tank_id"] = resolvers["tank"].resolve(tank_raw)
        if values["tank_id"] is None:
            reasons.append("tank_unknown" if tank_raw else "tank_missing")

        try:
            if batch.dataset == "fills":
                equipment_raw = _cell(row, mapping.get("equipment"))
                values["equipment_id"] = resolvers["equipment"].resolve(equipment_raw)
                if values["equipment_id"] is None:
                    reasons.append("equipment_unknown" if equipment_raw else "equipment_missing")
                litres = parse_number(_cell(row, mapping.get("litres")))
                if litres is None:
                    reasons.append("litres_missing")
                else:
                    values["litres"] = _litres(litres, unit)
                values["hour_meter"] = parse_number(_cell(row, mapping.get("hour_meter")))
                values["odometer"] = parse_number(_cell(row, mapping.get("odometer")))
                values["attendant"] = _cell(row, mapping.get("attendant")) or None
                values["operator"] = _cell(row, mapping.get("operator")) or None
                values["note"] = _cell(row, mapping.get("note")) or None
            elif batch.dataset == "deliveries":
                for key in ("invoiced_l", "received_l"):
                    number = parse_number(_cell(row, mapping.get(key)))
                    if number is None or number <= 0:
                        reasons.append(f"{key}_missing")
                    else:
                        values[key] = _litres(number, unit)
                values["supplier"] = _cell(row, mapping.get("supplier"))
                values["reference"] = _cell(row, mapping.get("reference"))
                if not values["supplier"]:
                    reasons.append("supplier_missing")
                if not values["reference"]:
                    reasons.append("reference_missing")
                values["vehicle_plate"] = _cell(row, mapping.get("vehicle_plate")) or None
                values["driver"] = _cell(row, mapping.get("driver")) or None
                values["note"] = _cell(row, mapping.get("note")) or None
            else:
                values["dip_cm"] = parse_number(_cell(row, mapping.get("dip_cm")))
                litres = parse_number(_cell(row, mapping.get("litres")))
                values["litres"] = _litres(litres, unit) if litres is not None else None
                if values["dip_cm"] is None and values["litres"] is None:
                    reasons.append("dip_value_required")
                values["note"] = _cell(row, mapping.get("note")) or None
        except ValueError as exc:
            reasons.append(str(exc))

        results.append(RowResult(position, "error" if reasons else "ready", reasons, values))

    if batch.dataset == "fills":
        _check_fills(db, tenant, results, settings)
    elif batch.dataset == "deliveries":
        _check_deliveries(db, tenant, results, settings)
    else:
        _check_dips(db, tenant, results)

    counts = {key: sum(1 for r in results if r.status == key) for key in ("ready", "review", "error", "duplicate")}
    dated = [r.values["occurred_at"] for r in results if r.status in ("ready", "review") and "occurred_at" in r.values]
    summary = {
        "rows": len(results),
        **counts,
        "missing_columns": missing_columns,
        "unknown": {
            kind: sorted(resolver.unknown.values(), key=lambda u: -u["rows"])
            for kind, resolver in resolvers.items()
        },
        "errors": [
            {"row": r.index + 2, "reasons": r.reasons}  # +2: header row and 1-based numbering
            for r in results
            if r.status == "error"
        ][:100],
        "date_from": min(dated).date().isoformat() if dated else None,
        "date_to": max(dated).date().isoformat() if dated else None,
    }
    return results, summary


def _check_fills(db: Session, tenant: dict, results: list[RowResult], settings) -> None:
    equipment_cache: dict[int, Equipment] = {}
    window = timedelta(minutes=int(settings.duplicate_window_min))
    candidates = [r for r in results if r.status == "ready"]

    by_unit: dict[int, list[RowResult]] = {}
    for result in candidates:
        by_unit.setdefault(result.values["equipment_id"], []).append(result)

    for equipment_id, rows in by_unit.items():
        unit = equipment_cache.get(equipment_id) or db.get(Equipment, equipment_id)
        equipment_cache[equipment_id] = unit
        meter_key = "odometer" if unit.usage_meter == "km" else "hour_meter"
        times = [r.values["occurred_at"] for r in rows]
        start, end = min(times) - timedelta(days=30), max(times) + timedelta(days=1)

        existing = (
            db.query(FuelTransaction)
            .filter(
                FuelTransaction.company_id == tenant["company_id"],
                FuelTransaction.mine_id == tenant["mine_id"],
                FuelTransaction.txn_type == "fill",
                FuelTransaction.status != "void",
                FuelTransaction.equipment_id == equipment_id,
                FuelTransaction.occurred_at >= start,
                FuelTransaction.occurred_at <= end,
            )
            .all()
        )
        timeline = [
            {
                "at": as_utc(e.occurred_at),
                "litres": Decimal(e.litres),
                "meter": Decimal(getattr(e, meter_key)) if getattr(e, meter_key) is not None and not e.meter_broken else None,
                "from_db": True,
                "result": None,
            }
            for e in existing
        ]
        for r in rows:
            meter = r.values.get(meter_key)
            timeline.append({"at": r.values["occurred_at"], "litres": r.values["litres"], "meter": meter, "from_db": False, "result": r})
        timeline.sort(key=lambda item: (item["at"], 0 if item["from_db"] else 1))

        for position, item in enumerate(timeline):
            result = item["result"]
            if result is None:
                continue
            earlier = [t for t in timeline[:position] if t["meter"] is not None and (t["from_db"] or t["result"].status in ("ready", "review"))]
            previous = earlier[-1] if earlier else None

            # Same unit and litres inside the window: already in the system, or
            # earlier in this file -> skip as a duplicate.
            twin = next(
                (
                    t for t in timeline[:position]
                    if abs(t["at"] - item["at"]) <= window
                    and abs(t["litres"] - item["litres"]) < Decimal("0.05")
                    and (t["from_db"] or t["result"].status in ("ready", "review"))
                ),
                None,
            )
            if twin is not None:
                result.status = "duplicate"
                result.reasons.append("duplicate_existing" if twin["from_db"] else "duplicate_in_file")
                continue

            check = rules.check_fill(
                fill=rules.FillInput(
                    occurred_at=item["at"],
                    litres=item["litres"],
                    meter=item["meter"],
                    meter_broken=item["meter"] is None,
                ),
                equipment=rules.EquipmentInfo(
                    fuel_tank_l=Decimal(unit.fuel_tank_l) if unit.fuel_tank_l is not None else None,
                    usage_meter=unit.usage_meter,
                    baseline_lph=None,
                ),
                previous=rules.PriorFill(previous["at"], previous["litres"], previous["meter"]) if previous else None,
                nearby=[],
                rules=rules.FillRules(
                    duplicate_window_min=int(settings.duplicate_window_min),
                    # Historical rows are late by definition; lateness is not checked on import.
                    late_entry_hours=10**6,
                ),
                now=item["at"],
            )
            if check.blocked:
                result.status = "error"
                result.reasons.append(check.block_code)
            else:
                flags = [f for f in check.flags if f != rules.FLAG_METER_BROKEN or item["meter"] is not None]
                if item["meter"] is None:
                    flags.append(rules.FLAG_METER_MISSING)
                result.values["flags"] = flags
                result.status = "review" if flags else "ready"


def _check_deliveries(db: Session, tenant: dict, results: list[RowResult], settings) -> None:
    tolerance = Decimal(settings.delivery_tolerance_pct)
    for result in results:
        if result.status != "ready":
            continue
        duplicate = db.query(FuelTransaction).filter(
            FuelTransaction.company_id == tenant["company_id"],
            FuelTransaction.mine_id == tenant["mine_id"],
            FuelTransaction.txn_type == "delivery",
            FuelTransaction.status != "void",
            FuelTransaction.reference == result.values["reference"],
            FuelTransaction.tank_id == result.values["tank_id"],
        ).first()
        if duplicate is not None:
            result.status = "duplicate"
            result.reasons.append("duplicate_existing")
            continue
        diff = result.values["received_l"] - result.values["invoiced_l"]
        pct = diff / result.values["invoiced_l"] * 100
        flags = []
        if abs(pct) > tolerance:
            flags.append(rules.FLAG_DELIVERY_SHORT if diff < 0 else rules.FLAG_DELIVERY_OVER)
        result.values["flags"] = flags
        result.status = "review" if flags else "ready"


def _check_dips(db: Session, tenant: dict, results: list[RowResult]) -> None:
    charts: dict[int, object] = {}
    for result in results:
        if result.status != "ready":
            continue
        tank_id = result.values["tank_id"]
        if result.values.get("dip_cm") is not None:
            if tank_id not in charts:
                charts[tank_id] = current_chart(db, tenant, tank_id)
            chart = charts[tank_id]
            if chart is None:
                result.status, result.reasons = "error", ["chart_missing"]
                continue
            try:
                result.values["litres"] = Decimal(str(dip_to_litres(chart.points, result.values["dip_cm"])))
                result.values["calibration_version"] = chart.version
            except CalibrationError as exc:
                result.status, result.reasons = "error", [exc.code]
                continue
        duplicate = db.query(FuelTankDip).filter(
            FuelTankDip.company_id == tenant["company_id"],
            FuelTankDip.mine_id == tenant["mine_id"],
            FuelTankDip.tank_id == tank_id,
            FuelTankDip.is_void.is_(False),
            FuelTankDip.measured_at == result.values["occurred_at"],
        ).first()
        if duplicate is not None:
            result.status = "duplicate"
            result.reasons.append("duplicate_existing")


def validate(db: Session, tenant: dict, batch: FuelImportBatch, now: datetime) -> dict:
    _results, summary = check_rows(db, tenant, batch, now)
    batch.summary = summary
    db.commit()
    return summary


# ------------------------------------------------------------
# Import and undo
# ------------------------------------------------------------

def commit(db: Session, tenant: dict, batch: FuelImportBatch, user, now: datetime) -> dict:
    if batch.status != "draft":
        raise _error("import_not_draft", "This import has already been run")
    results, summary = check_rows(db, tenant, batch, now)
    if summary["missing_columns"]:
        raise _error("column_missing", "Match every required column first")

    scope = dict(company_id=tenant["company_id"], mine_id=tenant["mine_id"])
    imported = 0
    for result in results:
        if result.status not in ("ready", "review"):
            continue
        v = result.values
        flags = v.get("flags", [])
        status = "needs_review" if flags else "validated"
        if batch.dataset == "fills":
            db.add(FuelTransaction(
                **scope,
                txn_type="fill",
                occurred_at=v["occurred_at"],
                equipment_id=v["equipment_id"],
                tank_id=v["tank_id"],
                litres=v["litres"],
                hour_meter=v.get("hour_meter"),
                odometer=v.get("odometer"),
                meter_broken=False,
                operator_ref=v.get("operator"),
                note=v.get("note"),
                attendant_name=v.get("attendant"),
                created_by_user_id=getattr(user, "id", None),
                source="excel",
                import_batch_id=batch.id,
                status=status,
                flags=flags,
            ))
        elif batch.dataset == "deliveries":
            db.add(FuelTransaction(
                **scope,
                txn_type="delivery",
                occurred_at=v["occurred_at"],
                tank_id=v["tank_id"],
                litres=v["received_l"],
                invoiced_l=v["invoiced_l"],
                supplier=v["supplier"],
                reference=v["reference"],
                vehicle_plate=v.get("vehicle_plate"),
                driver_name=v.get("driver"),
                note=v.get("note"),
                created_by_user_id=getattr(user, "id", None),
                source="excel",
                import_batch_id=batch.id,
                status=status,
                flags=flags,
            ))
        else:
            db.add(FuelTankDip(
                **scope,
                tank_id=v["tank_id"],
                measured_at=v["occurred_at"],
                dip_cm=v.get("dip_cm"),
                litres=v["litres"],
                calibration_version=v.get("calibration_version"),
                measured_by_name=user_name(user),
                source="excel",
                note=v.get("note"),
                import_batch_id=batch.id,
            ))
        imported += 1

    summary["imported"] = imported
    batch.summary = summary
    batch.status = "imported"
    batch.imported_at = now
    db.commit()
    db.refresh(batch)
    return summary


def undo(db: Session, tenant: dict, batch: FuelImportBatch, user, now: datetime) -> int:
    if batch.status != "imported":
        raise _error("import_not_imported", "Only a finished import can be undone")
    scope = dict(company_id=tenant["company_id"], mine_id=tenant["mine_id"], import_batch_id=batch.id)
    if batch.dataset == "dips":
        count = db.query(FuelTankDip).filter_by(**scope).update({FuelTankDip.is_void: True}, synchronize_session=False)
    else:
        count = (
            db.query(FuelTransaction)
            .filter_by(**scope)
            .filter(FuelTransaction.status != "void")
            .update({FuelTransaction.status: "void"}, synchronize_session=False)
        )
    batch.status = "undone"
    batch.undone_at = now
    batch.undone_by_name = user_name(user)
    db.commit()
    return count


def list_batches(db: Session, tenant: dict, limit: int = 30) -> list[FuelImportBatch]:
    return (
        db.query(FuelImportBatch)
        .filter_by(company_id=tenant["company_id"], mine_id=tenant["mine_id"])
        .filter(FuelImportBatch.status != "draft")
        .order_by(FuelImportBatch.created_at.desc(), FuelImportBatch.id.desc())
        .limit(limit)
        .all()
    )


def template_bytes(dataset: str) -> bytes:
    if dataset not in DATASETS:
        raise _error("dataset_unknown", "Choose fills, deliveries or dips")
    book = Workbook()
    sheet = book.active
    sheet.title = {"fills": "Түлш олголт", "deliveries": "Хүлээн авалт", "dips": "Савны хэмжилт"}[dataset]
    sheet.append(TEMPLATE_HEADERS[dataset])
    sheet.append(TEMPLATE_EXAMPLE[dataset])
    for column in sheet.columns:
        sheet.column_dimensions[column[0].column_letter].width = 18
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def serialize_batch(batch: FuelImportBatch, include_columns: bool = False) -> dict:
    out = {
        "id": batch.id,
        "dataset": batch.dataset,
        "filename": batch.filename,
        "status": batch.status,
        "rows": len(batch.rows or []),
        "mapping": batch.mapping,
        "options": batch.options,
        "summary": batch.summary,
        "created_by_name": batch.created_by_name,
        "created_at": as_utc(batch.created_at) if batch.created_at else None,
        "imported_at": as_utc(batch.imported_at) if batch.imported_at else None,
        "undone_at": as_utc(batch.undone_at) if batch.undone_at else None,
        "undone_by_name": batch.undone_by_name,
    }
    if include_columns:
        out["columns"] = batch.columns
        out["samples"] = [
            [row[i] if i < len(row) else "" for row in (batch.rows or [])[:3]]
            for i in range(len(batch.columns))
        ]
        out["fields"] = [
            {"key": key, "required": required}
            for key, (required, _names) in FIELDS[batch.dataset].items()
        ]
    return out
