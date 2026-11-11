"""
Wialon connector (Phase 5): engine hours, mileage and the fuel-level
sensor per machine, read from the site's Wialon account.

    token/login        -> session id (eid)
    core/search_items  -> units with counters, last position and sensors
    core/batch         -> unit/calc_last_message for the fuel sensor
    core/logout

Units are matched to machines by Equipment.telematics_ref (unit name or
unit id). The token is stored encrypted with the server key
FUEL_CONNECTOR_KEY (a Fernet key); without it nothing can be saved.

Counters are read as documented: cneh in hours, cnm in km (miles when
the Wialon account uses US or imperial units). An engine-hours value no
machine could reach is taken as seconds. Both are checked at the pilot.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.equipment import Equipment
from app.models.fuel import FuelConnector, FuelTelematicsReading
from app.services.fuel.common import as_utc, user_name

KIND = "wialon"
DEFAULT_HOST = "https://hst-api.wialon.com"
TIMEOUT_SECONDS = 20.0

FLAG_BASE = 0x1
FLAG_POSITION = 0x400
FLAG_SENSORS = 0x1000
FLAG_COUNTERS = 0x2000

INVALID_SENSOR_VALUE = -348201.3876
MILE_KM = 1.609344
HOURS_LIMIT = 500_000  # above this cneh must be seconds


def _error(code: str, message: str, status: int = 422) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


# ------------------------------------------------------------
# Token encryption
# ------------------------------------------------------------

def _fernet() -> Fernet:
    key = os.getenv("FUEL_CONNECTOR_KEY", "").strip()
    if not key:
        raise _error("connector_key_missing", "The server setting FUEL_CONNECTOR_KEY is not set")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, TypeError):
        raise _error("connector_key_missing", "FUEL_CONNECTOR_KEY is not a valid key")


def key_configured() -> bool:
    try:
        _fernet()
    except HTTPException:
        return False
    return True


def _decrypt(row: FuelConnector) -> str:
    if not row.token_encrypted:
        raise _error("token_required", "Enter the Wialon token")
    try:
        return _fernet().decrypt(row.token_encrypted.encode("ascii")).decode("utf-8")
    except InvalidToken:
        # The server key changed since the token was saved.
        raise _error("token_required", "Enter the Wialon token again")


# ------------------------------------------------------------
# Settings
# ------------------------------------------------------------

def normalize_host(raw: Optional[str]) -> str:
    text = (raw or "").strip()
    if not text:
        raise _error("host_required", "Enter the Wialon address")
    if "://" not in text:
        text = "https://" + text
    parts = urlsplit(text)
    if parts.scheme != "https" or not parts.hostname:
        raise _error("host_required", "Use an https:// address")
    path = re.sub(r"/wialon/ajax\.html$", "", parts.path.rstrip("/"))
    port = f":{parts.port}" if parts.port else ""
    return f"https://{parts.hostname}{port}{path}"


def get_connector(db: Session, tenant: dict) -> Optional[FuelConnector]:
    return (
        db.query(FuelConnector)
        .filter(FuelConnector.company_id == tenant["company_id"], FuelConnector.mine_id == tenant["mine_id"],
                FuelConnector.kind == KIND)
        .first()
    )


def save_connector(db: Session, tenant: dict, data, user) -> FuelConnector:
    row = get_connector(db, tenant)
    host = normalize_host(data.host)
    token = (data.token or "").strip()
    if token:
        encrypted = _fernet().encrypt(token.encode("utf-8")).decode("ascii")
    elif row is None or not row.token_encrypted:
        raise _error("token_required", "Enter the Wialon token")
    else:
        encrypted = None
    if row is None:
        row = FuelConnector(company_id=tenant["company_id"], mine_id=tenant["mine_id"], kind=KIND)
        db.add(row)
    if host != row.host or encrypted:
        row.status = "new"
        row.last_error = None
    row.host = host
    if encrypted:
        row.token_encrypted = encrypted
    row.match_by = data.match_by
    row.fuel_sensor = (data.fuel_sensor or "").strip()[:120] or None
    row.enabled = bool(data.enabled)
    row.updated_by_name = user_name(user)
    db.commit()
    db.refresh(row)
    return row


def serialize(db: Session, tenant: dict, row: Optional[FuelConnector], now: datetime) -> dict:
    since = now - timedelta(hours=24)
    recent = (
        db.query(func.count(FuelTelematicsReading.id), func.count(func.distinct(FuelTelematicsReading.equipment_id)))
        .filter(FuelTelematicsReading.company_id == tenant["company_id"], FuelTelematicsReading.mine_id == tenant["mine_id"],
                FuelTelematicsReading.source == KIND, FuelTelematicsReading.at >= since)
        .one()
    )
    base = {
        "kind": KIND,
        "key_configured": key_configured(),
        "default_host": DEFAULT_HOST,
        "readings_24h": int(recent[0] or 0),
        "units_24h": int(recent[1] or 0),
    }
    if row is None:
        return {**base, "exists": False, "host": None, "match_by": "name", "fuel_sensor": None, "enabled": False,
                "token_set": False, "status": "new", "last_sync_at": None, "last_error": None, "updated_by_name": None}
    return {
        **base,
        "exists": True,
        "host": row.host,
        "match_by": row.match_by,
        "fuel_sensor": row.fuel_sensor,
        "enabled": bool(row.enabled),
        "token_set": bool(row.token_encrypted),
        "status": row.status,
        "last_sync_at": as_utc(row.last_sync_at) if row.last_sync_at else None,
        "last_error": row.last_error,
        "updated_by_name": row.updated_by_name,
    }


# ------------------------------------------------------------
# Wialon calls
# ------------------------------------------------------------

class WialonApiError(Exception):
    def __init__(self, code):
        super().__init__(f"Wialon error {code}")
        self.code = code


class WialonClient:
    def __init__(self, host: str, http: Optional[httpx.Client] = None):
        self.url = f"{host}/wialon/ajax.html"
        self.http = http or httpx.Client(timeout=TIMEOUT_SECONDS)
        self.sid: Optional[str] = None

    def call(self, svc: str, params: dict):
        form = {"svc": svc, "params": json.dumps(params, separators=(",", ":"))}
        if self.sid:
            form["sid"] = self.sid
        try:
            response = self.http.post(self.url, data=form)
        except httpx.HTTPError:
            raise _error("wialon_unreachable", "Wialon could not be reached", status=502)
        if response.status_code != 200:
            raise _error("wialon_unreachable", f"Wialon answered {response.status_code}", status=502)
        try:
            body = response.json()
        except ValueError:
            raise _error("wialon_unreachable", "Wialon sent an unreadable answer", status=502)
        if isinstance(body, dict) and body.get("error"):
            raise WialonApiError(body.get("error"))
        return body

    def login(self, token: str) -> None:
        try:
            body = self.call("token/login", {"token": token, "fl": 1})
        except WialonApiError as exc:
            raise _error("wialon_login_failed", f"Wialon refused the token (error {exc.code})")
        self.sid = (body or {}).get("eid")
        if not self.sid:
            raise _error("wialon_login_failed", "Wialon gave no session")

    def units(self, with_sensors: bool) -> list[dict]:
        flags = FLAG_BASE | FLAG_POSITION | FLAG_COUNTERS | (FLAG_SENSORS if with_sensors else 0)
        body = self.call("core/search_items", {
            "spec": {"itemsType": "avl_unit", "propName": "sys_name", "propValueMask": "*", "sortType": "sys_name"},
            "force": 1, "flags": flags, "from": 0, "to": 0,
        })
        return list((body or {}).get("items") or [])

    def sensor_values(self, pairs: list[tuple[int, int]]) -> dict[int, Optional[float]]:
        if not pairs:
            return {}
        body = self.call("core/batch", {
            "params": [{"svc": "unit/calc_last_message", "params": {"unitId": unit, "sensors": [sensor], "flags": 1}}
                       for unit, sensor in pairs],
            "flags": 0,
        })
        values: dict[int, Optional[float]] = {}
        for (unit, sensor), answer in zip(pairs, body if isinstance(body, list) else []):
            raw = answer.get(str(sensor)) if isinstance(answer, dict) and not answer.get("error") else None
            values[unit] = _number(raw)
        return values

    def logout(self) -> None:
        if not self.sid:
            return
        try:
            self.call("core/logout", {})
        except (HTTPException, WialonApiError):
            pass
        self.sid = None


def _number(value) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if abs(number - INVALID_SENSOR_VALUE) < 0.001:
        return None
    return number


def _norm(text) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().casefold()


def _reading(unit: dict, fuel: Optional[float], now: datetime) -> dict:
    hours = _number(unit.get("cneh"))
    if hours is not None and hours > HOURS_LIMIT:
        hours = hours / 3600
    km = _number(unit.get("cnm"))
    if km is not None and unit.get("mu") in (1, 2):
        km = km * MILE_KM
    stamp = (unit.get("pos") or {}).get("t") or (unit.get("lmsg") or {}).get("t")
    at = datetime.fromtimestamp(int(stamp), tz=timezone.utc) if stamp else now
    return {
        "engine_hours": round(hours, 1) if hours is not None else None,
        "odometer_km": round(km, 1) if km is not None else None,
        "fuel_level_l": round(fuel, 1) if fuel is not None else None,
        "at": min(at, now),
    }


def _fuel_sensor_id(unit: dict, name: Optional[str]) -> Optional[int]:
    if not name:
        return None
    wanted = _norm(name)
    for sensor in (unit.get("sens") or {}).values():
        if _norm(sensor.get("n")) == wanted:
            return int(sensor["id"])
    return None


def _read(db: Session, tenant: dict, row: FuelConnector, http: Optional[httpx.Client]) -> dict:
    client = WialonClient(row.host, http)
    client.login(_decrypt(row))
    try:
        units = client.units(with_sensors=bool(row.fuel_sensor))
        pairs = [(int(u["id"]), sid) for u in units if (sid := _fuel_sensor_id(u, row.fuel_sensor)) is not None]
        fuel = client.sensor_values(pairs)
    finally:
        client.logout()

    machines = db.query(Equipment).filter(
        Equipment.company_id == tenant["company_id"], Equipment.mine_id == tenant["mine_id"],
        Equipment.is_active.is_(True), Equipment.telematics_ref.isnot(None),
    ).all()
    by_ref = {_norm(m.telematics_ref): m.id for m in machines if _norm(m.telematics_ref)}
    matched, unmatched = [], []
    for unit in units:
        ref = str(unit.get("id")) if row.match_by == "id" else unit.get("nm")
        equipment_id = by_ref.get(_norm(ref))
        if equipment_id is None:
            unmatched.append(str(unit.get("nm") or unit.get("id")))
            continue
        matched.append((equipment_id, unit, fuel.get(int(unit["id"]))))
    return {"units": units, "matched": matched, "unmatched": unmatched, "sensors_found": len(pairs)}


def _fail(db: Session, row: FuelConnector, exc: HTTPException) -> None:
    detail = exc.detail if isinstance(exc.detail, dict) else {}
    row.status = "error"
    row.last_error = (detail.get("code") or "error")[:300]
    db.commit()


def test_connection(db: Session, tenant: dict, now: datetime, http: Optional[httpx.Client] = None) -> dict:
    row = get_connector(db, tenant)
    if row is None or not row.host:
        raise _error("connector_missing", "Save the Wialon settings first")
    try:
        found = _read(db, tenant, row, http)
    except HTTPException as exc:
        _fail(db, row, exc)
        raise
    row.status = "ok"
    row.last_error = None
    db.commit()
    return {
        "ok": True,
        "units": len(found["units"]),
        "matched": len(found["matched"]),
        "unmatched": found["unmatched"][:20],
        "sensors_found": found["sensors_found"],
    }


def sync(db: Session, tenant: dict, now: datetime, http: Optional[httpx.Client] = None) -> dict:
    """Store one reading per matched unit (skipping a time already stored)."""

    row = get_connector(db, tenant)
    if row is None or not row.host:
        raise _error("connector_missing", "Save the Wialon settings first")
    try:
        found = _read(db, tenant, row, http)
    except HTTPException as exc:
        _fail(db, row, exc)
        raise
    saved = 0
    for equipment_id, unit, fuel in found["matched"]:
        values = _reading(unit, fuel, now)
        if all(values[k] is None for k in ("engine_hours", "odometer_km", "fuel_level_l")):
            continue
        exists = db.query(FuelTelematicsReading.id).filter(
            FuelTelematicsReading.company_id == tenant["company_id"], FuelTelematicsReading.mine_id == tenant["mine_id"],
            FuelTelematicsReading.equipment_id == equipment_id, FuelTelematicsReading.source == KIND,
            FuelTelematicsReading.at == values["at"],
        ).first()
        if exists:
            continue
        db.add(FuelTelematicsReading(company_id=tenant["company_id"], mine_id=tenant["mine_id"],
                                     equipment_id=equipment_id, source=KIND, **values))
        saved += 1
    row.status = "ok"
    row.last_error = None
    row.last_sync_at = now
    db.commit()
    return {"units": len(found["units"]), "matched": len(found["matched"]), "saved": saved,
            "unmatched": found["unmatched"][:20]}


def connector_tenants(db: Session) -> list[dict]:
    rows = db.query(FuelConnector).filter(FuelConnector.kind == KIND, FuelConnector.enabled.is_(True)).all()
    return [{"company_id": r.company_id, "mine_id": r.mine_id} for r in rows if r.host and r.token_encrypted]
