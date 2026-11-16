"""
The datasets Data Management knows how to import, check and publish.

Phase 1: Core's four daily reports. Each one is a single row per mine per
day in its public.*_daily table (the trusted, "Gold" table the dashboards
read). Publishing writes only the columns listed here; any other column on
the row (for example a coal mine's product_coal) keeps its value.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.data.files import FieldSpec


@dataclass(frozen=True)
class Column:
    key: str
    kind: str = "number"            # number | integer
    unit: str = ""
    min: Optional[float] = 0
    max: Optional[float] = None
    names: tuple[str, ...] = ()     # header names (normalised), Mongolian and English


@dataclass(frozen=True)
class Dataset:
    key: str                        # core.production
    module: str                     # core
    table: str                      # public.production_daily
    report_type: str                # name used in upload_logs and the old Upload page
    columns: tuple[Column, ...]
    plan_pairs: tuple[tuple[str, str], ...] = ()   # (plan, actual): warn when far apart

    @property
    def column_keys(self) -> list[str]:
        return [c.key for c in self.columns]

    def column(self, key: str) -> Column:
        return next(c for c in self.columns if c.key == key)


DATE_FIELD = "report_date"
DATE_NAMES = ("report date", "date", "огноо", "өдөр", "тайлангийн огноо", "day")

DATASETS: dict[str, Dataset] = {
    "core.production": Dataset(
        key="core.production",
        module="core",
        table="public.production_daily",
        report_type="Production",
        columns=(
            Column("ore_plan", unit="t", names=("ore plan", "хүдэр төлөвлөгөө", "хүдрийн төлөвлөгөө", "ore planned")),
            Column("ore_actual", unit="t", names=("ore actual", "хүдэр гүйцэтгэл", "хүдрийн гүйцэтгэл", "ore mined")),
            Column("waste_plan", unit="t", names=("waste plan", "хөрс төлөвлөгөө", "хөрсний төлөвлөгөө", "waste planned")),
            Column("waste_actual", unit="t", names=("waste actual", "хөрс гүйцэтгэл", "хөрсний гүйцэтгэл", "waste moved")),
        ),
        plan_pairs=(("ore_plan", "ore_actual"), ("waste_plan", "waste_actual")),
    ),
    "core.fleet": Dataset(
        key="core.fleet",
        module="core",
        table="public.fleet_daily",
        report_type="Fleet",
        columns=(
            Column("availability", unit="%", max=100, names=("availability", "бэлэн байдал", "техникийн бэлэн байдал")),
            Column("utilization", unit="%", max=100, names=("utilization", "utilisation", "ашиглалт", "ашиглалтын түвшин")),
        ),
    ),
    "core.plant": Dataset(
        key="core.plant",
        module="core",
        table="public.plant_daily",
        report_type="Plant",
        columns=(
            Column("throughput_plan", unit="t", names=("throughput plan", "боловсруулалт төлөвлөгөө", "боловсруулалтын төлөвлөгөө")),
            Column("throughput_actual", unit="t", names=("throughput actual", "боловсруулалт гүйцэтгэл", "боловсруулалтын гүйцэтгэл")),
            Column("recovery", unit="%", max=100, names=("recovery", "авалт", "металл авалт", "авалтын хувь")),
        ),
        plan_pairs=(("throughput_plan", "throughput_actual"),),
    ),
    "core.safety": Dataset(
        key="core.safety",
        module="core",
        table="public.safety_daily",
        report_type="Safety",
        columns=(
            Column("incidents", kind="integer", names=("incidents", "осол", "осол зөрчил", "ослын тоо")),
            Column("near_misses", kind="integer", names=("near misses", "near miss", "осолд дөхсөн", "осолд дөхсөн тохиолдол")),
            Column("critical_risks", kind="integer", names=("critical risks", "ноцтой эрсдэл", "өндөр эрсдэл")),
            Column("safety_score", unit="pts", max=100, names=("safety score", "аюулгүй байдлын оноо", "хаб оноо")),
        ),
    ),
}

DATASET_BY_REPORT_TYPE = {ds.report_type.lower(): ds for ds in DATASETS.values()}


def get_dataset(key: str) -> Optional[Dataset]:
    return DATASETS.get(key)


def fields(ds: Dataset) -> FieldSpec:
    spec: FieldSpec = {DATE_FIELD: (True, DATE_NAMES)}
    for column in ds.columns:
        spec[column.key] = (True, (column.key.replace("_", " "),) + column.names)
    return spec


def enabled(modules: dict[str, bool]) -> list[Dataset]:
    """Datasets for the modules switched on at this site."""

    return [ds for ds in DATASETS.values() if modules.get(ds.module, ds.module == "core")]


# ------------------------------------------------------------
# Reading and writing the trusted tables
# ------------------------------------------------------------

def _scope(tenant: dict) -> dict:
    return {"company_id": int(tenant["company_id"]), "mine_id": int(tenant["mine_id"])}


def _as_date(value) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _clean(ds: Dataset, row) -> dict:
    out = {}
    for column in ds.columns:
        value = row[column.key]
        if value is None:
            out[column.key] = None
        elif column.kind == "integer":
            out[column.key] = int(round(float(value)))
        else:
            out[column.key] = round(float(value), 4)
    return out


def read_days(db: Session, tenant: dict, ds: Dataset, days: list[date]) -> dict[date, dict]:
    """The published values for these days (missing days are left out)."""

    if not days:
        return {}
    cols = ", ".join(ds.column_keys)
    out: dict[date, dict] = {}
    rows = db.execute(
        text(
            f"SELECT report_date, {cols} FROM {ds.table} "
            "WHERE company_id = :company_id AND mine_id = :mine_id "
            "AND report_date >= :first AND report_date <= :last"
        ),
        {**_scope(tenant), "first": min(days), "last": max(days)},
    ).mappings().all()
    wanted = set(days)
    for row in rows:
        day = _as_date(row["report_date"])
        if day in wanted:
            out[day] = _clean(ds, row)
    return out


def present_days(db: Session, tenant: dict, ds: Dataset, first: date, last: date) -> set[date]:
    rows = db.execute(
        text(
            f"SELECT report_date FROM {ds.table} "
            "WHERE company_id = :company_id AND mine_id = :mine_id "
            "AND report_date >= :first AND report_date <= :last"
        ),
        {**_scope(tenant), "first": first, "last": last},
    ).all()
    return {_as_date(r[0]) for r in rows}


def first_day(db: Session, tenant: dict, ds: Dataset) -> Optional[date]:
    value = db.execute(
        text(f"SELECT MIN(report_date) FROM {ds.table} WHERE company_id = :company_id AND mine_id = :mine_id"),
        _scope(tenant),
    ).scalar()
    return _as_date(value) if value is not None else None


def last_seen(db: Session, tenant: dict, ds: Dataset):
    """(latest report day, when a row was last written)."""

    row = db.execute(
        text(
            f"SELECT MAX(report_date) AS last_day, MAX(created_at) AS last_written FROM {ds.table} "
            "WHERE company_id = :company_id AND mine_id = :mine_id"
        ),
        _scope(tenant),
    ).mappings().first()
    if not row or row["last_day"] is None:
        return None, None
    return _as_date(row["last_day"]), row["last_written"]


def write_day(db: Session, tenant: dict, ds: Dataset, day: date, values: dict) -> None:
    """Insert or replace one day, exactly as the old Upload did."""

    cols = ds.column_keys
    names = ", ".join(cols)
    params = ", ".join(f":{c}" for c in cols)
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in cols)
    db.execute(
        text(
            f"INSERT INTO {ds.table} (company_id, mine_id, mine_name, report_date, {names}) "
            f"VALUES (:company_id, :mine_id, :mine_name, :report_date, {params}) "
            "ON CONFLICT (company_id, mine_id, report_date) "
            f"DO UPDATE SET mine_name = EXCLUDED.mine_name, {updates}, created_at = CURRENT_TIMESTAMP"
        ),
        {
            **_scope(tenant),
            "mine_name": str(tenant.get("mine_name") or "").strip(),
            "report_date": day,
            **{c: values.get(c) for c in cols},
        },
    )


def delete_day(db: Session, tenant: dict, ds: Dataset, day: date) -> None:
    db.execute(
        text(f"DELETE FROM {ds.table} WHERE company_id = :company_id AND mine_id = :mine_id AND report_date = :report_date"),
        {**_scope(tenant), "report_date": day},
    )


def same_values(ds: Dataset, a: Optional[dict], b: Optional[dict]) -> bool:
    if a is None or b is None:
        return a is None and b is None
    for column in ds.columns:
        x, y = a.get(column.key), b.get(column.key)
        if x is None or y is None:
            if x is not y:
                return False
        elif abs(float(x) - float(y)) > 1e-6:
            return False
    return True
