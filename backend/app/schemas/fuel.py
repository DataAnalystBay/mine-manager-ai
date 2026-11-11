from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


TankKind = Literal["storage", "service", "bowser"]
EntrySource = Literal["web", "phone"]


# ------------------------------------------------------------
# Tanks, charts, prices, settings (board 08)
# ------------------------------------------------------------

class TankCreate(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: Optional[str] = Field(default=None, max_length=120)
    kind: TankKind = "storage"
    capacity_l: float = Field(gt=0, le=10_000_000)

    @field_validator("code")
    @classmethod
    def clean_code(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Tank code is required")
        return cleaned


class TankUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=120)
    kind: Optional[TankKind] = None
    capacity_l: Optional[float] = Field(default=None, gt=0, le=10_000_000)
    is_active: Optional[bool] = None


class TankResponse(BaseModel):
    id: int
    code: str
    name: Optional[str] = None
    kind: str
    capacity_l: float
    is_active: bool
    chart_version: Optional[int] = None
    chart_points: int = 0
    chart_range_cm: Optional[list[float]] = None
    last_dip: Optional["DipResponse"] = None


class CalibrationResponse(BaseModel):
    tank_id: int
    version: int
    points: list[list[float]]
    uploaded_by_name: Optional[str] = None
    created_at: Optional[datetime] = None


class PriceCreate(BaseModel):
    fuel_type: str = Field(default="diesel", min_length=1, max_length=30)
    price_per_l: float = Field(gt=0, le=1_000_000)
    effective_from: date


class PriceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fuel_type: str
    price_per_l: float
    effective_from: date
    created_by_name: Optional[str] = None


class SettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    stock_tolerance_pct: float
    lph_alert_pct: float
    lph_alert_days: int
    duplicate_window_min: int
    late_entry_hours: int
    savings_min_days_after: int
    operator_pin_required: bool
    timezone: str
    delivery_tolerance_pct: float = 0.5
    # Phase 5: reorder planning (board 09)
    safety_stock_l: Optional[float] = None
    supplier_lead_days: int = 2
    order_size_l: float = 18000
    default_supplier: Optional[str] = None


class SettingsUpdate(BaseModel):
    stock_tolerance_pct: Optional[float] = Field(default=None, gt=0, le=10)
    lph_alert_pct: Optional[float] = Field(default=None, gt=0, le=200)
    lph_alert_days: Optional[int] = Field(default=None, ge=1, le=30)
    duplicate_window_min: Optional[int] = Field(default=None, ge=1, le=240)
    late_entry_hours: Optional[int] = Field(default=None, ge=1, le=720)
    savings_min_days_after: Optional[int] = Field(default=None, ge=1, le=90)
    operator_pin_required: Optional[bool] = None
    delivery_tolerance_pct: Optional[float] = Field(default=None, gt=0, le=10)
    safety_stock_l: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    supplier_lead_days: Optional[int] = Field(default=None, ge=0, le=60)
    order_size_l: Optional[float] = Field(default=None, gt=0, le=10_000_000)
    default_supplier: Optional[str] = Field(default=None, max_length=120)


# ------------------------------------------------------------
# Fills (boards 02, M1, M2, M3)
# ------------------------------------------------------------

class FillCheckRequest(BaseModel):
    equipment_id: int
    tank_id: int
    litres: float = Field(le=100_000)
    hour_meter: Optional[float] = Field(default=None, ge=0)
    odometer: Optional[float] = Field(default=None, ge=0)
    meter_broken: bool = False
    occurred_at: Optional[datetime] = None


class FillCreate(FillCheckRequest):
    operator_ref: Optional[str] = Field(default=None, max_length=120)
    note: Optional[str] = Field(default=None, max_length=2000)
    source: EntrySource = "web"
    # Phase 5 (offline phone queue): id made on the phone, and when Save
    # was pressed there.
    client_ref: Optional[str] = Field(default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    recorded_at: Optional[datetime] = None


class PreviousFill(BaseModel):
    occurred_at: datetime
    litres: float
    meter: Optional[float] = None


class FillCheckResponse(BaseModel):
    blocked: bool
    block_code: Optional[str] = None
    flags: list[str]
    status: str
    meter_since_last: Optional[float] = None
    rate_since_last: Optional[float] = None
    baseline: Optional[float] = None
    rate_unit: str
    previous: Optional[PreviousFill] = None
    # Phase 5: true when an offline fill had already been received.
    duplicate_of_queue: bool = False


class TransactionResponse(BaseModel):
    id: int
    txn_type: str
    occurred_at: datetime
    equipment_id: Optional[int] = None
    equipment_code: Optional[str] = None
    equipment_class: Optional[str] = None
    tank_id: Optional[int] = None
    tank_code: Optional[str] = None
    litres: float
    hour_meter: Optional[float] = None
    odometer: Optional[float] = None
    meter_since_last: Optional[float] = None
    meter_broken: bool = False
    operator_ref: Optional[str] = None
    attendant_name: Optional[str] = None
    source: str
    status: str
    flags: list[str]
    note: Optional[str] = None
    created_at: Optional[datetime] = None
    # Deliveries and transfers (Phase 2)
    dest_tank_id: Optional[int] = None
    dest_tank_code: Optional[str] = None
    supplier: Optional[str] = None
    reference: Optional[str] = None
    invoiced_l: Optional[float] = None
    vehicle_plate: Optional[str] = None
    driver_name: Optional[str] = None
    fuel_temperature_c: Optional[float] = None


class TransactionSummary(BaseModel):
    fills: int
    litres: float
    needs_review: int
    price_per_l: Optional[float] = None
    cost: Optional[float] = None


class TransactionListResponse(BaseModel):
    items: list[TransactionResponse]
    total: int
    page: int
    page_size: int
    summary: TransactionSummary


class FillCreateResponse(BaseModel):
    transaction: TransactionResponse
    check: FillCheckResponse


class CorrectionRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)
    equipment_id: Optional[int] = None
    tank_id: Optional[int] = None
    litres: Optional[float] = Field(default=None, gt=0, le=100_000)
    hour_meter: Optional[float] = Field(default=None, ge=0)
    odometer: Optional[float] = Field(default=None, ge=0)
    meter_broken: Optional[bool] = None
    occurred_at: Optional[datetime] = None
    operator_ref: Optional[str] = Field(default=None, max_length=120)
    note: Optional[str] = Field(default=None, max_length=2000)
    void: bool = False

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("A reason of at least 3 characters is required")
        return cleaned


class HistoryEntry(BaseModel):
    kind: Literal["created", "corrected"]
    at: datetime
    by: Optional[str] = None
    source: Optional[str] = None
    reason: Optional[str] = None
    changes: dict = Field(default_factory=dict)


class TodayResponse(BaseModel):
    date: date
    fills: int
    litres: float
    needs_check: int
    items: list[TransactionResponse]


# ------------------------------------------------------------
# Dips (board M4)
# ------------------------------------------------------------

class DipPreviewRequest(BaseModel):
    tank_id: int
    dip_cm: float = Field(ge=0, le=10_000)


class DipPreviewResponse(BaseModel):
    tank_id: int
    dip_cm: float
    litres: float
    calibration_version: int
    previous: Optional["DipResponse"] = None


class DipCreate(BaseModel):
    tank_id: int
    dip_cm: Optional[float] = Field(default=None, ge=0, le=10_000)
    litres: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    measured_at: Optional[datetime] = None
    water_found: bool = False
    note: Optional[str] = Field(default=None, max_length=2000)
    source: EntrySource = "phone"


class DipResponse(BaseModel):
    id: int
    tank_id: int
    tank_code: Optional[str] = None
    measured_at: datetime
    dip_cm: Optional[float] = None
    litres: float
    calibration_version: Optional[int] = None
    water_found: bool
    measured_by_name: Optional[str] = None
    source: str


# ------------------------------------------------------------
# First day (board 10)
# ------------------------------------------------------------

class SetupStep(BaseModel):
    key: str
    done: bool
    count: int = 0
    total: Optional[int] = None
    available: bool = True


class DailyLitres(BaseModel):
    date: date
    litres: Optional[float] = None


class SetupProgressResponse(BaseModel):
    steps: list[SetupStep]
    steps_done: int
    steps_total: int
    baseline_days_collected: int
    baseline_days_required: int
    first_fill_date: Optional[date] = None
    fills: int
    litres: float
    fills_passing_pct: Optional[float] = None
    needs_review: int
    daily: list[DailyLitres]


TankResponse.model_rebuild()
DipPreviewResponse.model_rebuild()


# ------------------------------------------------------------
# Phase 2: deliveries, transfers, reconciliation, shifts
# ------------------------------------------------------------

class DeliveryPreviewRequest(BaseModel):
    tank_id: int
    # Dip before the delivery: a new reading in cm, an existing dip,
    # or (when both are empty) the tank's latest dip.
    before_cm: Optional[float] = Field(default=None, ge=0, le=10_000)
    before_dip_id: Optional[int] = None
    after_cm: float = Field(ge=0, le=10_000)
    invoiced_l: float = Field(gt=0, le=1_000_000)


class DeliveryCreate(DeliveryPreviewRequest):
    supplier: str = Field(min_length=1, max_length=120)
    reference: str = Field(min_length=1, max_length=120)
    vehicle_plate: Optional[str] = Field(default=None, max_length=30)
    driver_name: Optional[str] = Field(default=None, max_length=120)
    fuel_temperature_c: Optional[float] = Field(default=None, ge=-60, le=80)
    note: Optional[str] = Field(default=None, max_length=2000)
    source: EntrySource = "phone"
    # Driver and attendant both confirmed the readings (stands in for
    # signatures until photo/signature capture arrives).
    confirmed: bool = False


class DeliveryPreviewResponse(BaseModel):
    tank_id: int
    before_litres: float
    before_at: Optional[datetime] = None
    before_source: Literal["cm", "dip"]
    after_litres: float
    received: float
    invoiced: float
    difference: float
    difference_pct: float
    within_tolerance: bool
    tolerance_pct: float


class TransferCreate(BaseModel):
    from_tank_id: int
    to_tank_id: int
    litres: float = Field(gt=0, le=1_000_000)
    occurred_at: Optional[datetime] = None
    note: Optional[str] = Field(default=None, max_length=2000)
    source: EntrySource = "web"


class ShiftCloseLineInput(BaseModel):
    tank_id: int
    totalizer_start: Optional[float] = Field(default=None, ge=0)
    totalizer_end: Optional[float] = Field(default=None, ge=0)


class ShiftCloseRequest(BaseModel):
    handover_to_user_id: Optional[int] = None
    note: Optional[str] = Field(default=None, max_length=2000)
    lines: list[ShiftCloseLineInput] = Field(default_factory=list)
