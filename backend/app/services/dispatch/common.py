"""
Helpers shared by the Dispatch services.

The time helpers come from the Fuel module for now; decision T4 moves
them to a shared module in a separate change after Fuel Phase 4 merges.
"""

from __future__ import annotations

from fastapi import HTTPException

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
