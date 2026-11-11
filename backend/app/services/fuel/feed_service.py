"""
Open data feed (Phase 5): dispenser controllers, tank gauges, telematics
boxes or a small bridge push data with a per-mine key.

    POST /api/fuel/feed/v1/fills         one fill per item
    POST /api/fuel/feed/v1/tank-levels   one tank reading per item
    POST /api/fuel/feed/v1/telematics    one machine reading per item

Every item carries an `external_id`; pushing an accepted id again is
safe (reported as a duplicate, nothing saved twice). A rejected id can be
pushed again, for example once its machine has been added. Fills run
through the same rules as fills typed by people. Only a hash of each key
is stored.
"""

from __future__ import annotations

import csv
import hashlib
import io
import secrets
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.fuel import FuelFeedEvent, FuelFeedKey, FuelTankDip, FuelTelematicsReading
from app.schemas.fuel import FillCreate
from app.services.fuel import import_service, transaction_service
from app.services.fuel import validation as rules
from app.services.fuel.calibration import CalibrationError, dip_to_litres
from app.services.fuel.common import as_utc, site_zone, user_name
from app.services.fuel.setup_service import current_chart, get_settings, get_tank

KEY_PREFIX = "fmk_"
MAX_ITEMS = 1000
FEED_SOURCE = "feed"
LEVEL_SPACING = timedelta(minutes=15)
FUTURE_GRACE = timedelta(minutes=5)
KINDS = ("fill", "tank_level", "telematics")


# ------------------------------------------------------------
# Keys
# ------------------------------------------------------------

def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_key(db: Session, tenant: dict, name: str, user) -> tuple[FuelFeedKey, str]:
    name = (name or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail={"code": "key_name_required", "message": "Give the key a name"})
    raw = KEY_PREFIX + secrets.token_urlsafe(32)
    row = FuelFeedKey(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        name=name[:120],
        key_prefix=raw[:12],
        key_hash=_hash(raw),
        created_by_name=user_name(user),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row, raw


def list_keys(db: Session, tenant: dict) -> list[FuelFeedKey]:
    return (
        db.query(FuelFeedKey)
        .filter(FuelFeedKey.company_id == tenant["company_id"], FuelFeedKey.mine_id == tenant["mine_id"])
        .order_by(FuelFeedKey.created_at.desc(), FuelFeedKey.id.desc())
        .all()
    )


def revoke_key(db: Session, tenant: dict, key_id: int, now: datetime) -> FuelFeedKey:
    row = (
        db.query(FuelFeedKey)
        .filter(FuelFeedKey.company_id == tenant["company_id"], FuelFeedKey.mine_id == tenant["mine_id"], FuelFeedKey.id == key_id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Key not found")
    if row.revoked_at is None:
        row.revoked_at = now
        db.commit()
        db.refresh(row)
    return row


def authenticate(db: Session, raw: Optional[str], now: datetime) -> FuelFeedKey:
    if not raw or not raw.startswith(KEY_PREFIX):
        raise HTTPException(status_code=401, detail="A valid X-Fuel-Key header is required")
    row = db.query(FuelFeedKey).filter(FuelFeedKey.key_hash == _hash(raw)).first()
    if row is None or row.revoked_at is not None:
        raise HTTPException(status_code=401, detail="This feed key is not valid")
    row.last_used_at = now
    db.commit()
    return row


def serialize_key(row: FuelFeedKey) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "key_prefix": row.key_prefix,
        "created_by_name": row.created_by_name,
        "created_at": as_utc(row.created_at) if row.created_at else None,
        "last_used_at": as_utc(row.last_used_at) if row.last_used_at else None,
        "revoked_at": as_utc(row.revoked_at) if row.revoked_at else None,
    }


# ------------------------------------------------------------
# Parsing
# ------------------------------------------------------------

def parse_items(body: bytes, content_type: str) -> list[dict]:
    """A JSON list (or {"items": [...]}) or CSV with a header row."""

    text = body.decode("utf-8-sig", errors="replace").strip()
    if not text:
        return []
    if "csv" in (content_type or "") or (not text.startswith("[") and not text.startswith("{")):
        reader = csv.DictReader(io.StringIO(text))
        items = [{(k or "").strip(): (v or "").strip() for k, v in row.items()} for row in reader]
    else:
        import json

        try:
            data = json.loads(text)
        except ValueError:
            raise HTTPException(status_code=422, detail={"code": "feed_invalid", "message": "Send a JSON list or CSV"})
        items = data.get("items") if isinstance(data, dict) else data
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            raise HTTPException(status_code=422, detail={"code": "feed_invalid", "message": "Send a JSON list of objects"})
    if len(items) > MAX_ITEMS:
        raise HTTPException(status_code=413, detail={"code": "feed_too_large", "message": f"At most {MAX_ITEMS} items per call"})
    return items


class ItemError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _text(item: dict, key: str, required: bool = True) -> Optional[str]:
    value = item.get(key)
    if value is None or str(value).strip() == "":
        if required:
            raise ItemError("missing_field")
        return None
    return str(value).strip()


def _number(item: dict, key: str, required: bool = False) -> Optional[float]:
    value = item.get(key)
    if value is None or str(value).strip() == "":
        if required:
            raise ItemError("missing_field")
        return None
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        raise ItemError("bad_number")


def _time(item: dict, zone, now: datetime) -> datetime:
    raw = _text(item, "time")
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        try:
            value = import_service.parse_datetime(raw, "DD.MM.YYYY")
        except ValueError:
            raise ItemError("bad_time")
    at = as_utc(value, zone)
    if at > now + FUTURE_GRACE:
        raise ItemError("in_future")
    return at


# ------------------------------------------------------------
# Ingest
# ------------------------------------------------------------

def _seen(db: Session, tenant: dict, kind: str, external_id: str) -> Optional[FuelFeedEvent]:
    return (
        db.query(FuelFeedEvent)
        .filter(
            FuelFeedEvent.company_id == tenant["company_id"],
            FuelFeedEvent.mine_id == tenant["mine_id"],
            FuelFeedEvent.source == FEED_SOURCE,
            FuelFeedEvent.kind == kind,
            FuelFeedEvent.external_id == external_id,
        )
        .first()
    )


def _event(db: Session, tenant: dict, kind: str, external_id: str, status: str, now: datetime,
           reason: Optional[str] = None, record: tuple[Optional[str], Optional[int]] = (None, None), item: Any = None) -> FuelFeedEvent:
    # One row per external_id: a retried reject updates its row.
    row = _seen(db, tenant, kind, external_id[:120])
    if row is None:
        row = FuelFeedEvent(company_id=tenant["company_id"], mine_id=tenant["mine_id"], source=FEED_SOURCE,
                            kind=kind, external_id=external_id[:120])
        db.add(row)
    row.status = status
    row.reason = (reason or None) and reason[:200]
    row.record_type = record[0]
    row.record_id = record[1]
    row.payload = {k: str(v)[:120] for k, v in list((item or {}).items())[:20]}
    row.received_at = now
    try:
        db.commit()
    except IntegrityError:  # the same item arriving twice at once: the other push logged it
        db.rollback()
        row = _seen(db, tenant, kind, external_id[:120])
    return row


def _feed_user(key: FuelFeedKey):
    return SimpleNamespace(id=None, full_name=f"Feed · {key.name}", email=None, role=None, company_id=None)


def ingest(db: Session, key: FuelFeedKey, kind: str, items: list[dict], now: datetime) -> dict:
    tenant = {"company_id": key.company_id, "mine_id": key.mine_id}
    zone = site_zone(get_settings(db, tenant).timezone)
    resolvers = import_service._resolvers(db, tenant)
    results = []
    counts = {"accepted": 0, "duplicate": 0, "rejected": 0}
    for index, item in enumerate(items):
        external_id = str(item.get("external_id") or "").strip()
        if not external_id:
            results.append({"index": index, "status": "rejected", "reason": "missing_field"})
            counts["rejected"] += 1
            continue
        seen = _seen(db, tenant, kind, external_id[:120])
        if seen is not None and seen.status == "accepted":
            results.append({"index": index, "external_id": external_id, "status": "duplicate"})
            counts["duplicate"] += 1
            continue
        try:
            if kind == "fill":
                record = _fill(db, tenant, key, resolvers, item, zone, now)
            elif kind == "tank_level":
                record = _tank_level(db, tenant, key, resolvers, item, zone, now)
            else:
                record = _telematics(db, tenant, resolvers, item, zone, now)
        except ItemError as exc:
            db.rollback()
            _event(db, tenant, kind, external_id, "rejected", now, exc.code, item=item)
            results.append({"index": index, "external_id": external_id, "status": "rejected", "reason": exc.code})
            counts["rejected"] += 1
            continue
        _event(db, tenant, kind, external_id, "accepted", now, record=(record[0], record[1]), item=item)
        results.append({"index": index, "external_id": external_id, "status": "accepted", **record[2]})
        counts["accepted"] += 1
    return {**counts, "items": results}


def _fill(db, tenant, key, resolvers, item, zone, now):
    at = _time(item, zone, now)
    unit_id = resolvers["equipment"].resolve(_text(item, "unit"))
    if unit_id is None:
        raise ItemError("unit_unknown")
    tank_id = resolvers["tank"].resolve(_text(item, "tank"))
    if tank_id is None:
        raise ItemError("tank_unknown")
    litres = _number(item, "litres", required=True)
    data = FillCreate(
        equipment_id=unit_id,
        tank_id=tank_id,
        litres=litres,
        hour_meter=_number(item, "hour_meter"),
        odometer=_number(item, "odometer"),
        meter_broken=_number(item, "hour_meter") is None and _number(item, "odometer") is None,
        occurred_at=at,
        recorded_at=at,
        note=_text(item, "note", required=False),
        # Keeps the fill single even if the same item arrives twice at once.
        client_ref="feed-" + _hash(_text(item, "external_id"))[:40],
    )
    data.source = "api"
    try:
        row, _check = transaction_service.create_fill(db, tenant, data, _feed_user(key), now)
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        raise ItemError(detail.get("code") or "rejected")
    changed = False
    if data.meter_broken:
        # No reading sent is "no meter reading", not a broken meter (as in imports).
        row.flags = [f for f in (row.flags or []) if f != rules.FLAG_METER_BROKEN] + [rules.FLAG_METER_MISSING]
        row.status = "needs_review"
        changed = True
    if _text(item, "attendant", required=False):
        row.attendant_name = _text(item, "attendant", required=False)[:255]
        changed = True
    if changed:
        db.commit()
        db.refresh(row)
    return "transaction", row.id, {"record_id": row.id, "flags": list(row.flags or []), "record_status": row.status}


def _tank_level(db, tenant, key, resolvers, item, zone, now):
    at = _time(item, zone, now)
    tank_id = resolvers["tank"].resolve(_text(item, "tank"))
    if tank_id is None:
        raise ItemError("tank_unknown")
    tank = get_tank(db, tenant, tank_id)
    cm = _number(item, "cm")
    litres = _number(item, "litres")
    version = None
    if cm is not None:
        chart = current_chart(db, tenant, tank.id)
        if chart is None:
            raise ItemError("chart_missing")
        try:
            litres = dip_to_litres(chart.points, cm)
        except CalibrationError:
            raise ItemError("bad_number")
        version = chart.version
    elif litres is None:
        raise ItemError("missing_field")
    if litres < 0 or litres > float(tank.capacity_l) * 1.02:
        raise ItemError("bad_number")
    close = (
        db.query(FuelTankDip)
        .filter(
            FuelTankDip.company_id == tenant["company_id"],
            FuelTankDip.mine_id == tenant["mine_id"],
            FuelTankDip.tank_id == tank.id,
            FuelTankDip.is_void.is_(False),
            FuelTankDip.source == "gauge",
            FuelTankDip.measured_at > at - LEVEL_SPACING,
            FuelTankDip.measured_at < at + LEVEL_SPACING,
        )
        .first()
    )
    if close is not None:
        raise ItemError("level_too_soon")
    row = FuelTankDip(
        company_id=tenant["company_id"],
        mine_id=tenant["mine_id"],
        tank_id=tank.id,
        measured_at=at,
        dip_cm=cm,
        litres=round(litres, 1),
        calibration_version=version,
        water_found=False,
        measured_by_name=f"Feed · {key.name}",
        source="gauge",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return "dip", row.id, {"record_id": row.id, "litres": float(row.litres)}


def _telematics(db, tenant, resolvers, item, zone, now):
    at = _time(item, zone, now)
    unit_id = resolvers["equipment"].resolve(_text(item, "unit"))
    if unit_id is None:
        raise ItemError("unit_unknown")
    values = {k: _number(item, k) for k in ("engine_hours", "odometer_km", "fuel_level_l")}
    if all(v is None for v in values.values()):
        raise ItemError("missing_field")
    row = FuelTelematicsReading(company_id=tenant["company_id"], mine_id=tenant["mine_id"], equipment_id=unit_id,
                                at=at, source="feed", **values)
    db.add(row)
    db.commit()
    db.refresh(row)
    return "reading", row.id, {"record_id": row.id}


# ------------------------------------------------------------
# Event log
# ------------------------------------------------------------

def list_events(db: Session, tenant: dict, limit: int = 20) -> list[FuelFeedEvent]:
    return (
        db.query(FuelFeedEvent)
        .filter(FuelFeedEvent.company_id == tenant["company_id"], FuelFeedEvent.mine_id == tenant["mine_id"])
        .order_by(FuelFeedEvent.received_at.desc(), FuelFeedEvent.id.desc())
        .limit(limit)
        .all()
    )


def serialize_event(row: FuelFeedEvent) -> dict:
    return {
        "id": row.id,
        "source": row.source,
        "kind": row.kind,
        "external_id": row.external_id,
        "status": row.status,
        "reason": row.reason,
        "record_type": row.record_type,
        "record_id": row.record_id,
        "received_at": as_utc(row.received_at),
    }
