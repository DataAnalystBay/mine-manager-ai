"""Small shared helpers for Data Management."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException

# Core's daily reports have no site time zone of their own yet.
SITE_ZONE = ZoneInfo("Asia/Ulaanbaatar")


def utc_now() -> datetime:
    return datetime.now(UTC)


def site_today(now: datetime) -> date:
    return now.astimezone(SITE_ZONE).date()


def month_bounds(month: date) -> tuple[date, date]:
    first = month.replace(day=1)
    following = (first + timedelta(days=32)).replace(day=1)
    return first, following - timedelta(days=1)


def day_start_utc(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=SITE_ZONE).astimezone(UTC)


def as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def iso(value) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return as_utc(value).isoformat()
    return value.isoformat()


def user_name(user) -> Optional[str]:
    if user is None:
        return None
    name = str(getattr(user, "full_name", "") or "").strip()
    return name or str(getattr(user, "email", "") or "").strip() or None


def error(code: str, message: str, status_code: int = 422, **extra) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message, **extra})
