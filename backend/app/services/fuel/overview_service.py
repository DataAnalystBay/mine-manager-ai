"""
Fuel Overview (Target Design board 01): month to date for managers.

Every figure carries where it comes from. A figure whose source is
missing (no plan, no production report, no Actions yet) comes back as
None with that reason, never as 0.
"""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.models.fuel import FuelAnomaly, FuelImportBatch, FuelTransaction
from app.services.fuel import action_service, anomaly_service, consumption, explanations, plan_service, quality_service, reconciliation
from app.services.fuel.common import as_utc, local_date, local_day_bounds, site_zone
from app.services.fuel.setup_service import BASELINE_DAYS_REQUIRED, get_settings, price_on

MANUAL_SOURCES = ("web", "phone")


def _pct(actual: Optional[float], plan: Optional[float]) -> Optional[float]:
    if actual is None or not plan:
        return None
    return round((actual - plan) / plan * 100, 1)


def overview(db: Session, tenant: dict, user, now: datetime, month: Optional[date] = None) -> dict:
    settings = get_settings(db, tenant)
    zone = site_zone(settings.timezone)
    today = local_date(now, zone)
    first = (month or today).replace(day=1)
    days_in_month = calendar.monthrange(first.year, first.month)[1]
    month_last = first.replace(day=days_in_month)
    last = min(month_last, today)
    if last < first:  # a future month
        last = first
    start = local_day_bounds(first, zone)[0]
    end = local_day_bounds(last, zone)[1]

    # Fills month to date ----------------------------------------
    fills = (
        db.query(FuelTransaction)
        .filter(
            FuelTransaction.company_id == tenant["company_id"],
            FuelTransaction.mine_id == tenant["mine_id"],
            FuelTransaction.txn_type == "fill",
            FuelTransaction.status != "void",
            FuelTransaction.occurred_at >= start,
            FuelTransaction.occurred_at < end,
        )
        .all()
    )
    litres_by_day: dict[date, float] = {}
    by_source: dict[str, float] = {}
    for row in fills:
        day = local_date(as_utc(row.occurred_at), zone)
        litres_by_day[day] = litres_by_day.get(day, 0.0) + float(row.litres)
        by_source[row.source] = by_source.get(row.source, 0.0) + float(row.litres)
    litres = round(sum(litres_by_day.values()), 1)

    spend = 0.0
    priced = False
    price_now = None
    for day, value in litres_by_day.items():
        price = price_on(db, tenant, day)
        if price is not None:
            priced = True
            spend += value * float(price.price_per_l)
    current = price_on(db, tenant, last)
    if current is not None:
        price_now = float(current.price_per_l)

    # Plan ---------------------------------------------------------
    plan_row = plan_service.get_plan(db, tenant, first)
    plan_litres = float(plan_row.litres) if plan_row else None
    plan_per_day = plan_litres / days_in_month if plan_litres else None
    elapsed = (last - first).days + 1
    plan_to_date = round(plan_per_day * elapsed, 1) if plan_per_day else None
    daily = []
    for offset in range(elapsed):
        day = first + timedelta(days=offset)
        daily.append({
            "date": day,
            "litres": round(litres_by_day.get(day, 0.0), 1) if day in litres_by_day else None,
            "plan": round(plan_per_day, 1) if plan_per_day else None,
        })

    # Consumption, anomalies, stock -------------------------------
    cons = consumption.consumption(db, tenant, first, last, open_cases=anomaly_service.open_lph_cases(db, tenant))
    counts = anomaly_service.open_counts(db, tenant, user)
    active = anomaly_service.list_anomalies(db, tenant, user, status="active")

    month_variances = (
        db.query(FuelAnomaly)
        .filter(
            FuelAnomaly.company_id == tenant["company_id"],
            FuelAnomaly.mine_id == tenant["mine_id"],
            FuelAnomaly.kind == "stock_variance",
            FuelAnomaly.first_day >= first,
            FuelAnomaly.first_day <= last,
        )
        .all()
    )
    # Still open or under investigation: not yet explained.
    unexplained = [a for a in month_variances if a.status != "closed"]
    unexplained_litres = round(sum(float((a.params or {}).get("variance") or 0) for a in unexplained), 1)

    stock_alert = None
    open_stock = [a for a in active if a.kind == "stock_variance"]
    if open_stock:
        worst = sorted(open_stock, key=lambda a: (anomaly_service.SEVERITY_ORDER.get(a.severity, 9), str(a.first_day)), reverse=False)[0]
        stock_alert = {"anomaly_id": worst.id, "params": worst.params, "severity": worst.severity}
    summary = reconciliation.site_summary(db, tenant, now)

    briefing = None
    if active:
        top = sorted(active, key=lambda a: (anomaly_service.SEVERITY_ORDER.get(a.severity, 9), -float(a.est_litres or 0)))[0]
        briefing = {
            "anomaly_id": top.id,
            "kind": top.kind,
            "params": top.params,
            "step": explanations.first_step(top.kind, top.evidence or {}),
        }

    # Data trust ---------------------------------------------------
    quality = quality_service.month_quality(db, tenant, first, now)
    manual = sum(v for k, v in by_source.items() if k in MANUAL_SOURCES)
    excel = by_source.get("excel", 0.0)
    total_sources = sum(by_source.values())
    last_import = (
        db.query(FuelImportBatch)
        .filter(
            FuelImportBatch.company_id == tenant["company_id"],
            FuelImportBatch.mine_id == tenant["mine_id"],
            FuelImportBatch.status == "imported",
        )
        .order_by(FuelImportBatch.imported_at.desc())
        .first()
    )

    fill_days = (
        db.query(FuelTransaction.occurred_at)
        .filter(
            FuelTransaction.company_id == tenant["company_id"],
            FuelTransaction.mine_id == tenant["mine_id"],
            FuelTransaction.txn_type == "fill",
            FuelTransaction.status != "void",
        )
        .all()
    )
    days_collected = len({local_date(as_utc(row[0]), zone) for row in fill_days})

    above = [u for u in cons["units"] if u["vs_baseline_pct"] is not None or u["reason"] == "meter_not_moving"]
    above.sort(key=lambda u: (u["vs_baseline_pct"] is None, -(u["vs_baseline_pct"] or 0)))

    return {
        "month": first.isoformat()[:7],
        "from": first,
        "to": last,
        "today": today,
        "ready": days_collected >= BASELINE_DAYS_REQUIRED,
        "days_collected": days_collected,
        "days_required": BASELINE_DAYS_REQUIRED,
        "fills": len(fills),
        "litres": litres,
        "spend": round(spend) if priced else None,
        "price_per_l": price_now,
        "plan": {
            "litres": plan_litres,
            "to_date": plan_to_date,
            "per_day": round(plan_per_day, 1) if plan_per_day else None,
            "vs_pct": _pct(litres, plan_to_date),
            "spend_to_date": round(plan_to_date * price_now) if plan_to_date and price_now else None,
        },
        "daily": daily,
        "stock": {
            "alert": stock_alert,
            "tanks_checked_today": summary["tanks_checked_today"],
            "tanks_within_today": summary["tanks_within_today"],
            "tolerance_pct": summary["tolerance_pct"],
            "unexplained_litres": unexplained_litres,
            "unexplained_count": len(unexplained),
        },
        "kpis": cons["kpis"],
        "classes": cons["classes"],
        "units_above": above[:6],
        "anomalies": {
            "counts": counts,
            "top": [anomaly_service.serialize(a) for a in active[:3]],
        },
        "briefing": briefing,
        "savings": action_service.verified_in(db, tenant, first, last, rows=False),
        "actions": action_service.summary(db, tenant, now),
        "quality": {
            "passing_pct": quality["passing_pct"],
            "records": quality["records"],
            "needs_review": quality["needs_review"],
            "manual_pct": round(manual / total_sources * 100) if total_sources else None,
            "excel_pct": round(excel / total_sources * 100) if total_sources else None,
            "last_import": {
                "filename": last_import.filename,
                "at": as_utc(last_import.imported_at),
            } if last_import and last_import.imported_at else None,
        },
        "generated_at": as_utc(now),
    }
