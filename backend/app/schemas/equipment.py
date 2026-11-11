from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


EquipmentClass = Literal[
    "haul_truck",
    "excavator",
    "loader",
    "dozer",
    "light_vehicle",
    "other",
]

UsageMeter = Literal["hours", "km"]

BaselineSource = Literal["manufacturer", "history", "manual"]

DispatchRole = Literal["haul", "load", "support"]


class EquipmentBase(BaseModel):
    model: Optional[str] = Field(default=None, max_length=120)
    equipment_class: EquipmentClass = "other"
    fuel_tank_l: Optional[float] = Field(default=None, gt=0, le=100000)
    usage_meter: UsageMeter = "hours"
    baseline_lph: Optional[float] = Field(default=None, gt=0, le=10000)
    baseline_source: Optional[BaselineSource] = None
    telematics_ref: Optional[str] = Field(default=None, max_length=120)
    # Mine Dispatch fields (optional; Fuel never sends them).
    dispatch_role: Optional[DispatchRole] = None
    nominal_payload_t: Optional[float] = Field(default=None, gt=0, le=500)
    has_driver_phone: bool = False


class EquipmentCreate(EquipmentBase):
    code: str = Field(min_length=1, max_length=50)

    @field_validator("code")
    @classmethod
    def clean_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("Equipment code is required")
        return cleaned


class EquipmentUpdate(BaseModel):
    code: Optional[str] = Field(default=None, min_length=1, max_length=50)
    model: Optional[str] = Field(default=None, max_length=120)
    equipment_class: Optional[EquipmentClass] = None
    fuel_tank_l: Optional[float] = Field(default=None, gt=0, le=100000)
    usage_meter: Optional[UsageMeter] = None
    baseline_lph: Optional[float] = Field(default=None, gt=0, le=10000)
    baseline_source: Optional[BaselineSource] = None
    # Phase 3: changing a baseline needs a reason (kept in the audit log).
    baseline_reason: Optional[str] = Field(default=None, max_length=500)
    telematics_ref: Optional[str] = Field(default=None, max_length=120)
    dispatch_role: Optional[DispatchRole] = None
    nominal_payload_t: Optional[float] = Field(default=None, gt=0, le=500)
    has_driver_phone: Optional[bool] = None
    is_active: Optional[bool] = None

    @field_validator("has_driver_phone")
    @classmethod
    def driver_phone_not_null(cls, value: Optional[bool]) -> Optional[bool]:
        # Omit the field to leave it unchanged; null is not a value.
        if value is None:
            raise ValueError("has_driver_phone must be true or false")
        return value

    @field_validator("code")
    @classmethod
    def clean_code(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("Equipment code cannot be empty")
        return cleaned


class EquipmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    model: Optional[str] = None
    equipment_class: str
    fuel_tank_l: Optional[float] = None
    usage_meter: str
    baseline_lph: Optional[float] = None
    baseline_source: Optional[str] = None
    telematics_ref: Optional[str] = None
    dispatch_role: Optional[str] = None
    nominal_payload_t: Optional[float] = None
    has_driver_phone: bool = False
    is_active: bool
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
