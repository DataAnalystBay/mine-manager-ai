"""Helpers shared by the fuel services."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


UTC = timezone.utc
DEFAULT_TIMEZONE = "Asia/Ulaanbaatar"


def site_zone(name: Optional[str]) -> ZoneInfo:
    try:
        return ZoneInfo(name or DEFAULT_TIMEZONE)
    except ZoneInfoNotFoundError:
        return ZoneInfo(DEFAULT_TIMEZONE)


def as_utc(value: datetime, zone: Optional[ZoneInfo] = None) -> datetime:
    """
    Normalise a datetime to aware UTC.

    A naive value coming from the client is read as site-local time.
    A naive value read back from the database is already UTC.
    """

    if value.tzinfo is None:
        if zone is not None:
            return value.replace(tzinfo=zone).astimezone(UTC)
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def utc_now() -> datetime:
    return datetime.now(UTC)


def local_day_bounds(day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, tzinfo=zone).astimezone(UTC)
    end = (datetime.combine(day, time.min, tzinfo=zone) + timedelta(days=1)).astimezone(UTC)
    return start, end


def local_date(value: datetime, zone: ZoneInfo) -> date:
    return as_utc(value).astimezone(zone).date()


def num(value) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def dec(value) -> Optional[Decimal]:
    if value is None:
        return None
    return Decimal(str(value))


def user_name(user) -> Optional[str]:
    if user is None:
        return None
    return getattr(user, "full_name", None) or getattr(user, "email", None)
