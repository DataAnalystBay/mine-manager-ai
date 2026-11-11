"""Mine Dispatch API schemas, Phase D1 (setup and master data)."""

from __future__ import annotations

import re
from datetime import date, datetime, time
from typing import Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.dispatch import ALERT_CHANNELS, ALERT_RECIPIENTS, DELAY_RECORDERS


MaterialKind = Literal["ore", "waste", "other"]
PointKind = Literal["load", "dump", "fuel", "workshop", "other"]
PointStatus = Literal["active", "preparing", "inactive"]
DelayCategory = Literal["technical", "operating", "planned"]
AlertSeverity = Literal["critical", "warning", "info", "watch"]

# Roles that can be chosen to approve the shift report (Setup, D8).
# Null in the settings row means all of them (Superintendent and above).
REPORT_APPROVER_CHOICES = ("superintendent", "mine manager", "general manager", "administrator")

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _clean(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _required(value: str, what: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError(f"{what} is required")
    return cleaned


class _Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ------------------------------------------------------------
# Settings
# ------------------------------------------------------------

class SettingsResponse(_Orm):
    id: int
    timezone: str
    checker_undo_minutes: int
    min_load_interval_min: float
    radio_match_window_min: int
    report_approval_minutes: int
    report_approver_roles: Optional[list[str]] = None
    morning_email_enabled: bool
    morning_email_time: str
    morning_email_roles: Optional[list[str]] = None
    alert_repeat_minutes: int
    crew_rotation_days: int
    crew_rotation_anchor: Optional[date] = None
    report_language: str
    updated_at: Optional[datetime] = None


class SettingsUpdate(BaseModel):
    timezone: Optional[str] = Field(default=None, max_length=50)
    checker_undo_minutes: Optional[int] = Field(default=None, ge=0, le=30)
    min_load_interval_min: Optional[float] = Field(default=None, gt=0, le=60)
    radio_match_window_min: Optional[int] = Field(default=None, ge=1, le=60)
    report_approval_minutes: Optional[int] = Field(default=None, ge=5, le=720)
    # Who may approve or return the shift report (D8); an empty list is refused.
    report_approver_roles: Optional[list[str]] = None
    morning_email_enabled: Optional[bool] = None
    morning_email_time: Optional[str] = None
    morning_email_roles: Optional[list[str]] = None
    alert_repeat_minutes: Optional[int] = Field(default=None, ge=1, le=240)
    crew_rotation_days: Optional[int] = Field(default=None, ge=1, le=60)
    crew_rotation_anchor: Optional[date] = None
    report_language: Optional[Literal["mn", "en"]] = None

    @field_validator("timezone")
    @classmethod
    def known_zone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Unknown time zone '{value}'") from exc
        return value

    @field_validator("morning_email_time")
    @classmethod
    def hh_mm(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not _HHMM.match(value):
            raise ValueError("Use HH:MM, e.g. 08:15")
        return value

    @field_validator("morning_email_roles")
    @classmethod
    def known_roles(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        if value is None:
            return value
        unknown = sorted(set(value) - set(ALERT_RECIPIENTS))
        if unknown:
            raise ValueError(f"Unknown roles: {', '.join(unknown)}")
        return list(dict.fromkeys(value))

    @field_validator("report_approver_roles")
    @classmethod
    def approver_roles(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        if value is None:
            return value
        unknown = sorted(set(value) - set(REPORT_APPROVER_CHOICES))
        if unknown:
            raise ValueError(f"Unknown roles: {', '.join(unknown)}")
        if not value:
            raise ValueError("Choose at least one role that approves the shift report")
        return list(dict.fromkeys(value))


# ------------------------------------------------------------
# Shift patterns and crews
# ------------------------------------------------------------

class ShiftPatternCreate(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=120)
    name_en: Optional[str] = Field(default=None, max_length=120)
    start_time: time
    end_time: time
    sort: int = Field(default=0, ge=0, le=100)

    _code = field_validator("code")(lambda v: _required(v, "Code"))
    _name = field_validator("name")(lambda v: _required(v, "Name"))

    @model_validator(mode="after")
    def not_zero_length(self):
        if self.start_time == self.end_time:
            raise ValueError("A shift cannot start and end at the same time")
        return self


class ShiftPatternUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    name_en: Optional[str] = Field(default=None, max_length=120)
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    sort: Optional[int] = Field(default=None, ge=0, le=100)
    is_active: Optional[bool] = None


class ShiftPatternResponse(_Orm):
    id: int
    code: str
    name: str
    name_en: Optional[str] = None
    start_time: time
    end_time: time
    crosses_midnight: bool
    minutes: int
    sort: int
    is_active: bool


class CrewCreate(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=120)

    _code = field_validator("code")(lambda v: _required(v, "Code"))
    _name = field_validator("name")(lambda v: _required(v, "Name"))


class CrewUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    is_active: Optional[bool] = None


class CrewResponse(_Orm):
    id: int
    code: str
    name: str
    is_active: bool


# ------------------------------------------------------------
# Materials and load factors
# ------------------------------------------------------------

class MaterialCreate(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=120)
    name_en: Optional[str] = Field(default=None, max_length=120)
    kind: MaterialKind = "other"

    _code = field_validator("code")(lambda v: _required(v, "Code"))
    _name = field_validator("name")(lambda v: _required(v, "Name"))


class MaterialUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    name_en: Optional[str] = Field(default=None, max_length=120)
    kind: Optional[MaterialKind] = None
    is_active: Optional[bool] = None


class MaterialResponse(_Orm):
    id: int
    code: str
    name: str
    name_en: Optional[str] = None
    kind: str
    is_active: bool


class LoadFactorCreate(BaseModel):
    material_id: int
    truck_model: str = Field(min_length=1, max_length=120)
    tonnes: float = Field(gt=0, le=500)
    valid_from: date
    source: Optional[str] = Field(default=None, max_length=255)
    sample_trips: Optional[int] = Field(default=None, ge=1, le=100000)

    _model = field_validator("truck_model")(lambda v: _required(v, "Truck model"))
    _source = field_validator("source")(_clean)


class VoidRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)

    _reason = field_validator("reason")(lambda v: _required(v, "Reason"))


class LoadFactorResponse(_Orm):
    id: int
    material_id: int
    truck_model: str
    tonnes: float
    valid_from: date
    source: Optional[str] = None
    sample_trips: Optional[int] = None
    created_by_name: Optional[str] = None
    created_at: Optional[datetime] = None
    is_void: bool
    void_reason: Optional[str] = None
    voided_by_name: Optional[str] = None
    voided_at: Optional[datetime] = None


class CurrentFactorResponse(BaseModel):
    """The factor in force for one material and truck model on a date."""

    material_id: int
    truck_model: str
    on_date: date
    factor: Optional[LoadFactorResponse] = None
    # Shown instead of a number when no factor is set (missing is not zero).
    missing: bool


# ------------------------------------------------------------
# Points and routes
# ------------------------------------------------------------

class PointCreate(BaseModel):
    kind: PointKind
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=120)
    bench: Optional[str] = Field(default=None, max_length=30)
    allowed_material_ids: Optional[list[int]] = None
    capacity_tph: Optional[float] = Field(default=None, gt=0, le=100000)
    status: PointStatus = "active"
    status_note: Optional[str] = Field(default=None, max_length=255)
    min_load_interval_min: Optional[float] = Field(default=None, gt=0, le=60)
    diagram_x: Optional[float] = Field(default=None, ge=0, le=10000)
    diagram_y: Optional[float] = Field(default=None, ge=0, le=10000)

    _code = field_validator("code")(lambda v: _required(v, "Code"))
    _name = field_validator("name")(lambda v: _required(v, "Name"))
    _bench = field_validator("bench")(_clean)
    _note = field_validator("status_note")(_clean)


class PointUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    bench: Optional[str] = Field(default=None, max_length=30)
    allowed_material_ids: Optional[list[int]] = None
    capacity_tph: Optional[float] = Field(default=None, gt=0, le=100000)
    status: Optional[PointStatus] = None
    status_note: Optional[str] = Field(default=None, max_length=255)
    min_load_interval_min: Optional[float] = Field(default=None, gt=0, le=60)
    diagram_x: Optional[float] = Field(default=None, ge=0, le=10000)
    diagram_y: Optional[float] = Field(default=None, ge=0, le=10000)


class PointResponse(_Orm):
    id: int
    kind: str
    code: str
    name: str
    bench: Optional[str] = None
    allowed_material_ids: Optional[list[int]] = None
    capacity_tph: Optional[float] = None
    status: str
    status_note: Optional[str] = None
    min_load_interval_min: Optional[float] = None
    diagram_x: Optional[float] = None
    diagram_y: Optional[float] = None


class _RouteLimits(BaseModel):
    @model_validator(mode="after")
    def min_below_max(self):
        low = getattr(self, "cycle_min_minutes", None)
        high = getattr(self, "cycle_max_minutes", None)
        if low is not None and high is not None and low >= high:
            raise ValueError("The minimum cycle must be below the maximum")
        return self


class RouteCreate(_RouteLimits):
    code: str = Field(min_length=1, max_length=50)
    name: Optional[str] = Field(default=None, max_length=120)
    from_point_id: int
    to_point_id: int
    distance_km: Optional[float] = Field(default=None, gt=0, le=200)
    cycle_min_minutes: Optional[float] = Field(default=None, gt=0, le=600)
    cycle_max_minutes: Optional[float] = Field(default=None, gt=0, le=600)

    _code = field_validator("code")(lambda v: _required(v, "Code"))
    _name = field_validator("name")(_clean)


class RouteUpdate(_RouteLimits):
    name: Optional[str] = Field(default=None, max_length=120)
    distance_km: Optional[float] = Field(default=None, gt=0, le=200)
    cycle_min_minutes: Optional[float] = Field(default=None, gt=0, le=600)
    cycle_max_minutes: Optional[float] = Field(default=None, gt=0, le=600)
    is_active: Optional[bool] = None


class RouteResponse(_Orm):
    id: int
    code: str
    name: Optional[str] = None
    from_point_id: int
    to_point_id: int
    distance_km: Optional[float] = None
    cycle_min_minutes: Optional[float] = None
    cycle_max_minutes: Optional[float] = None
    is_active: bool


# ------------------------------------------------------------
# Delay reasons and alert rules
# ------------------------------------------------------------

def _recorders(value: Optional[list[str]]) -> Optional[list[str]]:
    if value is None:
        return value
    if not value:
        raise ValueError("Say who may record this reason")
    # "system" is only for the computed reasons (queue, waiting).
    allowed = set(DELAY_RECORDERS) - {"system"}
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ValueError("Unknown recorders: " + ", ".join(unknown))
    return list(dict.fromkeys(value))


class DelayReasonCreate(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=120)
    name_en: Optional[str] = Field(default=None, max_length=120)
    category: DelayCategory
    recorded_by: list[str] = Field(default_factory=lambda: ["dispatcher"])
    notify_maintenance: bool = False
    note_required: bool = False
    sort: int = Field(default=50, ge=0, le=1000)

    _code = field_validator("code")(lambda v: _required(v, "Code"))
    _name = field_validator("name")(lambda v: _required(v, "Name"))
    _who = field_validator("recorded_by")(_recorders)


class DelayReasonUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    name_en: Optional[str] = Field(default=None, max_length=120)
    category: Optional[DelayCategory] = None
    recorded_by: Optional[list[str]] = None
    notify_maintenance: Optional[bool] = None
    note_required: Optional[bool] = None
    sort: Optional[int] = Field(default=None, ge=0, le=1000)
    is_active: Optional[bool] = None

    _who = field_validator("recorded_by")(_recorders)


class DelayReasonResponse(_Orm):
    id: int
    code: str
    name: str
    name_en: Optional[str] = None
    category: str
    recorded_by: list[str]
    is_computed: bool
    notify_maintenance: bool
    note_required: bool
    sort: int
    is_active: bool


class AlertRuleUpdate(BaseModel):
    params: Optional[dict[str, float]] = None
    severity: Optional[AlertSeverity] = None
    recipient_roles: Optional[list[str]] = None
    # Extra addresses (no app role needed); an empty list clears them.
    recipient_emails: Optional[list[str]] = None
    channels: Optional[list[str]] = None
    is_active: Optional[bool] = None

    @field_validator("recipient_emails")
    @classmethod
    def plain_emails(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        if value is None:
            return value
        cleaned = list(dict.fromkeys(v.strip().lower() for v in value if v and v.strip()))
        bad = [v for v in cleaned if not _EMAIL.match(v)]
        if bad:
            raise ValueError(f"Not an email address: {', '.join(bad)}")
        if len(cleaned) > 10:
            raise ValueError("At most 10 extra addresses per rule")
        return cleaned

    @field_validator("params")
    @classmethod
    def positive(cls, value: Optional[dict[str, float]]) -> Optional[dict[str, float]]:
        if value is not None and any(v <= 0 for v in value.values()):
            raise ValueError("Thresholds must be above zero")
        return value

    @field_validator("recipient_roles")
    @classmethod
    def known_recipients(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        if value is None:
            return value
        unknown = sorted(set(value) - set(ALERT_RECIPIENTS))
        if unknown:
            raise ValueError(f"Unknown recipients: {', '.join(unknown)}")
        if not value:
            raise ValueError("Choose at least one recipient")
        return list(dict.fromkeys(value))

    @field_validator("channels")
    @classmethod
    def known_channels(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        if value is None:
            return value
        unknown = sorted(set(value) - set(ALERT_CHANNELS))
        if unknown:
            raise ValueError(f"Unknown channels: {', '.join(unknown)}")
        if not value:
            raise ValueError("Choose at least one channel")
        return list(dict.fromkeys(value))


class AlertRuleResponse(_Orm):
    id: int
    rule_key: str
    params: dict
    severity: str
    recipient_roles: list[str]
    recipient_emails: list[str] = Field(default_factory=list)
    channels: list[str]
    requires: Optional[str] = None
    is_active: bool
    # Channels the site cannot use yet (e.g. "sms" with no SMS provider).
    unavailable_channels: list[str] = Field(default_factory=list)


# ------------------------------------------------------------
# Equipment, data sources, setup summary
# ------------------------------------------------------------

class DispatchEquipmentResponse(BaseModel):
    """A shared registry row as Dispatch Setup shows it."""

    id: int
    code: str
    model: Optional[str] = None
    equipment_class: str
    dispatch_role: Optional[str] = None
    nominal_payload_t: Optional[float] = None
    has_driver_phone: bool
    is_active: bool
    # Modules that use this machine, e.g. ["dispatch", "fuel"].
    modules: list[str]


class DataSourceResponse(BaseModel):
    key: str
    status: Literal["connected", "ready", "not_connected", "not_licensed", "not_built"]
    phase: Optional[str] = None
    detail: Optional[dict] = None


class SetupSummaryResponse(BaseModel):
    shift_patterns: int
    crews: int
    materials: int
    load_factors: int
    points: dict[str, int]
    routes: int
    delay_reasons: int
    alert_rules: int
    haul_trucks: int
    loading_units: int
    # What still blocks a first shift, e.g. ["load_factors", "routes"].
    missing: list[str]


class DefaultsResponse(BaseModel):
    added: dict[str, int]
