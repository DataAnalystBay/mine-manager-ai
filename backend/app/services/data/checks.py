"""
Checks run on an uploaded file before anything is published.

Errors stop the whole file from being published (as the old Upload did):
    column_missing   a required column is not matched to the file
    missing_date / bad_date / date_in_future
    missing_value / bad_number / not_whole / out_of_range
    duplicate_date   the same day twice in one file

Warnings are allowed once someone accepts them:
    replaces_published   the day is already published with other values
    far_from_plan        actual below 25% or above 200% of plan
    same_file            this exact file was published before

Rows equal to what is already published are "unchanged" and skipped.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dc_field
from datetime import date
from typing import Optional

from sqlalchemy.orm import Session

from app.services.data import datasets as ds_mod
from app.services.data.datasets import DATE_FIELD, Dataset
from app.services.data.files import parse_datetime, parse_number

FAR_LOW = 0.25
FAR_HIGH = 2.0
DATE_FORMATS = ("DD.MM.YYYY", "YYYY-MM-DD", "MM/DD/YYYY")


@dataclass
class Finding:
    rule: str
    severity: str                   # error | warning
    row: Optional[int] = None       # file row, header = 1
    field: Optional[str] = None
    day: Optional[date] = None
    params: dict = dc_field(default_factory=dict)


@dataclass
class Record:
    row: int
    day: date
    values: dict
    change: str = "new"             # new | changed | unchanged
    old: Optional[dict] = None


@dataclass
class CheckResult:
    records: list[Record]
    findings: list[Finding]

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "error"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "warning"]

    def summary(self, total_rows: int) -> dict:
        days = [r.day for r in self.records]
        return {
            "rows": total_rows,
            "ready": len(self.records) if not self.errors else 0,
            "errors": len(self.errors),
            "warnings": len(self.warnings),
            "error_rows": len({f.row for f in self.errors if f.row is not None}),
            "new_days": sum(1 for r in self.records if r.change == "new"),
            "changed_days": sum(1 for r in self.records if r.change == "changed"),
            "unchanged_days": sum(1 for r in self.records if r.change == "unchanged"),
            "first_day": min(days).isoformat() if days else None,
            "last_day": max(days).isoformat() if days else None,
        }


def _cell(row: list[str], index: Optional[int]) -> str:
    if index is None or index < 0 or index >= len(row):
        return ""
    return str(row[index] or "").strip()


def check(
    db: Session,
    tenant: dict,
    ds: Dataset,
    rows: list[list[str]],
    mapping: dict,
    options: Optional[dict],
    today: date,
    same_file_batch: Optional[dict] = None,
) -> CheckResult:
    options = options or {}
    date_format = options.get("date_format") if options.get("date_format") in DATE_FORMATS else "DD.MM.YYYY"
    findings: list[Finding] = []

    missing = [key for key in [DATE_FIELD] + ds.column_keys if mapping.get(key) is None]
    for key in missing:
        findings.append(Finding("column_missing", "error", field=key))
    if missing:
        return CheckResult([], findings)

    parsed: list[Record] = []
    for offset, row in enumerate(rows):
        number = offset + 2
        row_errors = []
        raw_date = _cell(row, mapping.get(DATE_FIELD))
        day = None
        if not raw_date:
            row_errors.append(Finding("missing_date", "error", number, DATE_FIELD))
        else:
            try:
                day = parse_datetime(raw_date, date_format).date()
            except ValueError:
                row_errors.append(Finding("bad_date", "error", number, DATE_FIELD, params={"value": raw_date[:40]}))
        if day is not None and day > today:
            row_errors.append(Finding("date_in_future", "error", number, DATE_FIELD, day, {"value": day.isoformat()}))

        values = {}
        for column in ds.columns:
            raw = _cell(row, mapping.get(column.key))
            if raw == "":
                row_errors.append(Finding("missing_value", "error", number, column.key, day))
                continue
            try:
                number_value = parse_number(raw)
            except ValueError:
                row_errors.append(Finding("bad_number", "error", number, column.key, day, {"value": raw[:40]}))
                continue
            value = float(number_value)
            if column.kind == "integer" and value % 1 != 0:
                row_errors.append(Finding("not_whole", "error", number, column.key, day, {"value": value}))
                continue
            if (column.min is not None and value < column.min) or (column.max is not None and value > column.max):
                row_errors.append(Finding("out_of_range", "error", number, column.key, day,
                                          {"value": value, "min": column.min, "max": column.max}))
                continue
            values[column.key] = int(value) if column.kind == "integer" else round(value, 4)

        findings.extend(row_errors)
        if not row_errors and day is not None:
            parsed.append(Record(number, day, values))

    # The same day twice in one file: which one is right is unknown.
    by_day: dict[date, list[Record]] = {}
    for record in parsed:
        by_day.setdefault(record.day, []).append(record)
    duplicates = {day for day, items in by_day.items() if len(items) > 1}
    for day in sorted(duplicates):
        for record in by_day[day]:
            findings.append(Finding("duplicate_date", "error", record.row, DATE_FIELD, day,
                                    {"rows": [r.row for r in by_day[day]]}))
    records = [r for r in parsed if r.day not in duplicates]

    published = ds_mod.read_days(db, tenant, ds, [r.day for r in records])
    for record in records:
        old = published.get(record.day)
        if old is None:
            record.change = "new"
        elif ds_mod.same_values(ds, old, record.values):
            record.change = "unchanged"
        else:
            record.change = "changed"
            record.old = old
            findings.append(Finding("replaces_published", "warning", record.row, None, record.day,
                                    {"old": old, "new": record.values}))
        for plan_key, actual_key in ds.plan_pairs:
            plan, actual = record.values.get(plan_key), record.values.get(actual_key)
            if plan and plan > 0 and actual is not None:
                ratio = actual / plan
                if ratio < FAR_LOW or ratio > FAR_HIGH:
                    findings.append(Finding("far_from_plan", "warning", record.row, actual_key, record.day,
                                            {"plan": plan, "actual": actual, "pct": round(ratio * 100, 1),
                                             "plan_field": plan_key}))

    if same_file_batch:
        findings.append(Finding("same_file", "warning", params=same_file_batch))
    return CheckResult(records, findings)
