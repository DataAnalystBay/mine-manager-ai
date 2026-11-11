"""Monthly fuel plans (litres per month), entered by an administrator."""

from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.fuel import FuelMonthlyPlan
from app.services.fuel.common import user_name


def month_start(value: date) -> date:
    return value.replace(day=1)


def parse_month(text: str) -> date:
    try:
        year, month = (int(part) for part in text.split("-"))
        return date(year, month, 1)
    except (ValueError, TypeError):
        raise HTTPException(status_code=422, detail={"code": "month_invalid", "message": "Use YYYY-MM"})


def _scoped(db: Session, tenant: dict):
    return db.query(FuelMonthlyPlan).filter(
        FuelMonthlyPlan.company_id == tenant["company_id"],
        FuelMonthlyPlan.mine_id == tenant["mine_id"],
    )


def get_plan(db: Session, tenant: dict, month: date) -> Optional[FuelMonthlyPlan]:
    return _scoped(db, tenant).filter(FuelMonthlyPlan.month == month_start(month)).first()


def list_plans(db: Session, tenant: dict) -> list[FuelMonthlyPlan]:
    return _scoped(db, tenant).order_by(FuelMonthlyPlan.month.desc()).limit(24).all()


def set_plan(db: Session, tenant: dict, month: date, litres: Optional[float], user) -> Optional[FuelMonthlyPlan]:
    """Create, change or (litres None) remove a month's plan."""

    row = get_plan(db, tenant, month)
    if litres is None:
        if row is not None:
            db.delete(row)
            db.commit()
        return None
    if row is None:
        row = FuelMonthlyPlan(
            company_id=tenant["company_id"],
            mine_id=tenant["mine_id"],
            month=month_start(month),
            litres=litres,
        )
        db.add(row)
    row.litres = litres
    row.set_by_name = user_name(user)
    db.commit()
    db.refresh(row)
    return row


def serialize(row: FuelMonthlyPlan) -> dict:
    return {
        "month": row.month.isoformat()[:7],
        "litres": float(row.litres),
        "set_by_name": row.set_by_name,
        "updated_at": row.updated_at,
    }
