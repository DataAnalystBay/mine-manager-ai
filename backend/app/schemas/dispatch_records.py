"""Mine Dispatch API schemas, Phase D2 (shifts, plans, records, sync)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


def _required(value: str, what: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError(f"{what} is required")
    return cleaned


class ShiftCreate(BaseModel):
    pattern_id: int
    shift_date: date
    crew_id: Optional[int] = None


# ------------------------------------------------------------
# Plans
# ------------------------------------------------------------

class PlanTruckIn(BaseModel):
    truck_equipment_id: int
    driver_name: Optional[str] = Field(default=None, max_length=255)
    driver_user_id: Optional[int] = None
    uncertain: bool = False
    uncertain_note: Optional[str] = Field(default=None, max_length=255)


class PlanLoaderIn(BaseModel):
    loader_equipment_id: int
    operator_name: Optional[str] = Field(default=None, max_length=255)
    operator_user_id: Optional[int] = None
    checker_user_id: Optional[int] = None
    checker_name: Optional[str] = Field(default=None, max_length=255)
    load_point_id: Optional[int] = None
    material_id: Optional[int] = None
    dump_point_id: Optional[int] = None
    route_id: Optional[int] = None
    planned_trips: Optional[int] = Field(default=None, ge=0, le=5000)
    planned_loads_per_hour: Optional[float] = Field(default=None, gt=0, le=200)
    note: Optional[str] = Field(default=None, max_length=2000)
    trucks: list[PlanTruckIn] = Field(default_factory=list)


class PlanItemIn(BaseModel):
    kind: Literal["planned_delay", "blast", "note"]
    reason_id: Optional[int] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    scope: Literal["all", "list"] = "all"
    equipment_ids: Optional[list[int]] = None
    text: Optional[str] = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def times_in_order(self):
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("A planned item must end after it starts")
        return self


class PlanUpdate(BaseModel):
    loaders: list[PlanLoaderIn] = Field(default_factory=list)
    items: list[PlanItemIn] = Field(default_factory=list)
    note: Optional[str] = Field(default=None, max_length=2000)


class PlanCreate(BaseModel):
    copy_from_shift_id: Optional[int] = None


# ------------------------------------------------------------
# Assignments
# ------------------------------------------------------------

class AssignmentMove(BaseModel):
    truck_equipment_id: int
    # Null = take the truck off every loading unit.
    loader_equipment_id: Optional[int] = None
    reason: Optional[str] = Field(default=None, max_length=1000)
    at: Optional[datetime] = None


class AssignmentPreview(BaseModel):
    truck_equipment_id: int
    loader_equipment_id: int


# ------------------------------------------------------------
# Trips
# ------------------------------------------------------------

class TripCreate(BaseModel):
    truck_equipment_id: int
    loader_equipment_id: int
    loaded_at: Optional[datetime] = None
    material_id: Optional[int] = None
    load_point_id: Optional[int] = None
    dump_point_id: Optional[int] = None
    route_id: Optional[int] = None
    driver_name: Optional[str] = Field(default=None, max_length=255)
    note: Optional[str] = Field(default=None, max_length=2000)


class TripDump(BaseModel):
    dumped_at: Optional[datetime] = None
    # True when the dispatcher confirms without a recorded dump time.
    confirm: bool = False


class TripCorrection(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
    void: bool = False
    truck_equipment_id: Optional[int] = None
    loader_equipment_id: Optional[int] = None
    material_id: Optional[int] = None
    load_point_id: Optional[int] = None
    dump_point_id: Optional[int] = None
    route_id: Optional[int] = None
    loaded_at: Optional[datetime] = None
    dumped_at: Optional[datetime] = None
    driver_name: Optional[str] = Field(default=None, max_length=255)
    note: Optional[str] = Field(default=None, max_length=2000)

    _reason = field_validator("reason")(lambda v: _required(v, "Reason"))


class ReviewRequest(BaseModel):
    note: Optional[str] = Field(default=None, max_length=1000)


# ------------------------------------------------------------
# Delays
# ------------------------------------------------------------

class DelayCreate(BaseModel):
    equipment_ids: list[int] = Field(min_length=1, max_length=200)
    reason_id: int
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    note: Optional[str] = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def times_in_order(self):
        if self.started_at and self.ended_at and self.ended_at < self.started_at:
            raise ValueError("A delay cannot end before it starts")
        return self


class DelayEnd(BaseModel):
    ended_at: Optional[datetime] = None


class DelayCorrection(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
    void: bool = False
    reason_id: Optional[int] = None
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    note: Optional[str] = Field(default=None, max_length=2000)

    _reason = field_validator("reason")(lambda v: _required(v, "Reason"))


class MaintenanceAck(BaseModel):
    by_name: str = Field(min_length=1, max_length=255)
    expected_ready_at: Optional[datetime] = None

    _by = field_validator("by_name")(lambda v: _required(v, "Name"))


# ------------------------------------------------------------
# Shift report, handover notes, alerts (Phase D4)
# ------------------------------------------------------------

class ReportApprove(BaseModel):
    # The supervisor ticks "counts and notes checked" (board 07).
    confirmed: bool = False


class ReportReturn(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)

    _reason = field_validator("reason")(lambda v: _required(v, "Reason"))


class ReportEmail(BaseModel):
    # True: build the message and recipients, send nothing.
    dry_run: bool = True


class HandoverNoteCreate(BaseModel):
    text: str = Field(min_length=2, max_length=2000)
    equipment_id: Optional[int] = None

    _text = field_validator("text")(lambda v: _required(v, "Note"))


# ------------------------------------------------------------
# Phone sync
# ------------------------------------------------------------

OpType = Literal["load.create", "load.undo", "delay.start", "delay.end", "shift.close", "conflict.resolve"]


class SyncOp(BaseModel):
    client_uuid: str = Field(min_length=8, max_length=64)
    seq: int = Field(ge=0)
    type: OpType
    device_time: datetime
    base: dict[str, Any] = Field(default_factory=dict)
    payload: dict[str, Any] = Field(default_factory=dict)


class SyncRequest(BaseModel):
    device_id: str = Field(min_length=8, max_length=64)
    device_now: datetime
    app_version: Optional[str] = Field(default=None, max_length=30)
    pending: Optional[int] = Field(default=None, ge=0)
    ops: list[SyncOp] = Field(default_factory=list, max_length=200)
