"""
Helpers shared by the Dispatch services.

The time helpers come from the Fuel module for now; decision T4 moves
them to a shared module in a separate change after Fuel Phase 4 merges.
"""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.services.fuel.common import (  # noqa: F401  (re-exported)
    as_utc,
    local_date,
    num,
    site_zone,
    user_name,
    utc_now,
)


def error(code: str, message: str, status_code: int = 422) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def scope(tenant: dict) -> dict:
    return {"company_id": tenant["company_id"], "mine_id": tenant["mine_id"]}


def iso(value):
    """UTC ISO string for JSON, None stays None."""

    return as_utc(value).isoformat() if value is not None else None


def insert_missing(db: Session, model, values: dict, keys: list[str]) -> None:
    """
    INSERT ... ON CONFLICT (keys) DO NOTHING, inside the caller's transaction.

    For rows made on first use (the current shift, the site's settings):
    when several requests arrive together, e.g. phones syncing as a shift
    starts, the ones that lose the race find the row instead of failing,
    and nothing else the request did is rolled back. Read the row after.
    """

    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:  # pragma: no cover - other databases are not used
        db.add(model(**values))
        db.flush()
        return
    db.execute(insert(model).values(**values).on_conflict_do_nothing(index_elements=keys))
