"""
Fuel Phase 5 open data feed: machine-to-machine pushes authenticated by
the X-Fuel-Key header (no user login), plus the admin endpoints to issue
and revoke keys, read what was received and set up the Wialon connector.
"""

import logging
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_administrator, require_mine_management
from app.database import get_db
from app.models.user import User
from app.services.audit_log_service import log_audit
from app.services.fuel import connector_service, feed_service
from app.services.fuel.common import utc_now
from app.services.module_license_service import is_module_enabled, require_module

logger = logging.getLogger(__name__)

fuel_tenant = require_module("fuel")

# Machine pushes: the key is the only credential.
feed_router = APIRouter(prefix="/api/fuel/feed/v1", tags=["Fuel Management · Data feed"])

# People: issue keys and read the log.
router = APIRouter(prefix="/api/fuel", tags=["Fuel Management · Data feed"], dependencies=[Depends(get_current_user)])


class KeyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class WialonSettings(BaseModel):
    host: Optional[str] = Field(default=None, max_length=255)
    # Left empty on later saves: the stored token is kept.
    token: Optional[str] = Field(default=None, max_length=200)
    match_by: Literal["name", "id"] = "name"
    fuel_sensor: Optional[str] = Field(default=None, max_length=120)
    enabled: bool = True


def feed_key(
    x_fuel_key: str = Header(default="", alias="X-Fuel-Key"),
    db: Session = Depends(get_db),
):
    key = feed_service.authenticate(db, x_fuel_key, utc_now())
    if not is_module_enabled(db, key.company_id, key.mine_id, "fuel"):
        raise HTTPException(status_code=403, detail="Fuel Management is not enabled for this site")
    return key


async def _push(kind: str, request: Request, key, db: Session) -> dict:
    items = feed_service.parse_items(await request.body(), request.headers.get("content-type", ""))
    result = feed_service.ingest(db, key, kind, items, utc_now())
    logger.info("Fuel feed %s from key %s: %s accepted, %s duplicate, %s rejected",
                kind, key.id, result["accepted"], result["duplicate"], result["rejected"])
    return result


@feed_router.post("/fills")
async def push_fills(request: Request, key=Depends(feed_key), db: Session = Depends(get_db)):
    return await _push("fill", request, key, db)


@feed_router.post("/tank-levels")
async def push_tank_levels(request: Request, key=Depends(feed_key), db: Session = Depends(get_db)):
    return await _push("tank_level", request, key, db)


@feed_router.post("/telematics")
async def push_telematics(request: Request, key=Depends(feed_key), db: Session = Depends(get_db)):
    return await _push("telematics", request, key, db)


def _audit(db: Session, user: User, action: str, key, description: str, entity_type: str = "FUEL_FEED_KEY") -> None:
    try:
        log_audit(db=db, company_id=user.company_id, actor_user=user, action=action,
                  entity_type=entity_type, entity_id=key.id, entity_name=getattr(key, "name", None) or "Wialon",
                  description=description)
    except Exception:
        logger.exception("Audit log failed for %s", action)


@router.get("/feed-keys")
def feed_keys(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    return [feed_service.serialize_key(row) for row in feed_service.list_keys(db, tenant)]


@router.post("/feed-keys", status_code=201)
def feed_key_create(
    data: KeyRequest,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row, raw = feed_service.create_key(db, tenant, data.name, current_user)
    _audit(db, current_user, "CREATE_FUEL_FEED_KEY", row, f"Key {row.key_prefix}… created")
    # The full key is returned this once only.
    return {**feed_service.serialize_key(row), "key": raw}


@router.post("/feed-keys/{key_id}/revoke")
def feed_key_revoke(
    key_id: int,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = feed_service.revoke_key(db, tenant, key_id, utc_now())
    _audit(db, current_user, "REVOKE_FUEL_FEED_KEY", row, f"Key {row.key_prefix}… revoked")
    return feed_service.serialize_key(row)


@router.get("/feed-events")
def feed_events(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mine_management),
):
    return [feed_service.serialize_event(row) for row in feed_service.list_events(db, tenant)]


@router.get("/connectors/wialon")
def wialon_get(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    return connector_service.serialize(db, tenant, connector_service.get_connector(db, tenant), utc_now())


@router.put("/connectors/wialon")
def wialon_save(
    data: WialonSettings,
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    row = connector_service.save_connector(db, tenant, data, current_user)
    _audit(db, current_user, "UPDATE_FUEL_CONNECTOR", row,
           f"Wialon connector saved ({row.host}{', token changed' if data.token else ''})", entity_type="FUEL_CONNECTOR")
    return connector_service.serialize(db, tenant, row, utc_now())


@router.post("/connectors/wialon/test")
def wialon_test(
    tenant: dict = Depends(fuel_tenant),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_administrator),
):
    return connector_service.test_connection(db, tenant, utc_now())
