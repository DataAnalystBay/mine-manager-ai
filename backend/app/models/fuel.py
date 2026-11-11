"""
Fuel Management data model (Phase 1: foundation + recording).

Every table is scoped by company_id + mine_id. Users live in the
public schema; fuel rows keep the acting user's id and a name
snapshot instead of a foreign key, so records stay readable even
if a user is removed later.

Measurement rule from the Target Design: dispensed fuel, consumed
fuel and tank inventory are separate measurements. This module
stores dispensing (fuel_transactions) and inventory (fuel_tank_dips)
separately and never derives one from the other.
"""

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from app.database import Base


TANK_KINDS = ("storage", "service", "bowser")

TRANSACTION_TYPES = ("fill", "delivery", "transfer")

TRANSACTION_SOURCES = ("web", "phone", "excel", "api")

TRANSACTION_STATUSES = (
    "validated",
    "needs_review",
    "corrected",
    "void",
)


class _Timestamps:
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class FuelTank(_Timestamps, Base):
    __tablename__ = "fuel_tanks"

    __table_args__ = (
        UniqueConstraint(
            "company_id", "mine_id", "code",
            name="uq_fuel_tanks_tenant_code",
        ),
        Index("ix_fuel_tanks_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    code = Column(String(50), nullable=False)
    name = Column(String(120), nullable=True)

    # storage | service | bowser
    kind = Column(String(20), nullable=False, default="storage")

    capacity_l = Column(Numeric(12, 1), nullable=False)

    is_active = Column(Boolean, nullable=False, default=True)


class FuelTankCalibration(_Timestamps, Base):
    """
    Calibration chart: converts a dipstick reading in cm to
    litres. Each upload is a new version; only one is current.
    """

    __tablename__ = "fuel_tank_calibrations"

    __table_args__ = (
        UniqueConstraint(
            "tank_id", "version",
            name="uq_fuel_tank_calibrations_tank_version",
        ),
        Index(
            "ix_fuel_tank_calibrations_tenant",
            "company_id", "mine_id",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    tank_id = Column(
        Integer,
        ForeignKey("fuel_tanks.id", ondelete="CASCADE"),
        nullable=False,
    )

    version = Column(Integer, nullable=False)

    # [[cm, litres], ...] sorted by cm ascending.
    points = Column(JSON, nullable=False)

    is_current = Column(Boolean, nullable=False, default=True)

    uploaded_by_user_id = Column(Integer, nullable=True)
    uploaded_by_name = Column(String(255), nullable=True)


class FuelPrice(_Timestamps, Base):
    """One site price per fuel type, each with an effective date."""

    __tablename__ = "fuel_prices"

    __table_args__ = (
        UniqueConstraint(
            "company_id", "mine_id", "fuel_type", "effective_from",
            name="uq_fuel_prices_tenant_type_date",
        ),
        Index("ix_fuel_prices_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    fuel_type = Column(String(30), nullable=False, default="diesel")
    price_per_l = Column(Numeric(12, 2), nullable=False)
    effective_from = Column(Date, nullable=False)

    created_by_user_id = Column(Integer, nullable=True)
    created_by_name = Column(String(255), nullable=True)


class FuelSettings(_Timestamps, Base):
    """Rules and tolerances for one mine (Target Design board 08)."""

    __tablename__ = "fuel_settings"

    __table_args__ = (
        UniqueConstraint(
            "company_id", "mine_id",
            name="uq_fuel_settings_tenant",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    stock_tolerance_pct = Column(Numeric(5, 2), nullable=False, default=0.5)
    lph_alert_pct = Column(Numeric(5, 1), nullable=False, default=15)
    lph_alert_days = Column(Integer, nullable=False, default=3)
    duplicate_window_min = Column(Integer, nullable=False, default=10)
    late_entry_hours = Column(Integer, nullable=False, default=24)
    savings_min_days_after = Column(Integer, nullable=False, default=7)
    operator_pin_required = Column(Boolean, nullable=False, default=False)
    timezone = Column(String(50), nullable=False, default="Asia/Ulaanbaatar")
    # Phase 2: received vs invoiced litres on a delivery.
    delivery_tolerance_pct = Column(Numeric(5, 2), nullable=False, default=0.5)

    # Phase 4: morning email, monthly PDF and alerts (board 12).
    email_morning_enabled = Column(Boolean, nullable=False, default=False)
    email_morning_time = Column(String(5), nullable=False, default="07:30")
    email_monthly_enabled = Column(Boolean, nullable=False, default=False)
    email_monthly_day = Column(Integer, nullable=False, default=2)
    email_alerts_enabled = Column(Boolean, nullable=False, default=False)
    email_roles = Column(JSON, nullable=True)
    report_language = Column(String(5), nullable=False, default="mn")

    # Phase 5: reorder planning (board 09).
    safety_stock_l = Column(Numeric(12, 1), nullable=True)
    supplier_lead_days = Column(Integer, nullable=False, default=2)
    order_size_l = Column(Numeric(12, 1), nullable=False, default=18000)
    default_supplier = Column(String(120), nullable=True)


class FuelTransaction(_Timestamps, Base):
    """
    Every litre in and out: fills (tank -> machine), deliveries
    (supplier -> tank) and transfers (tank -> tank).

    Phase 1 records fills. Delivery and transfer columns exist so
    Phase 2 needs no schema change for them.
    """

    __tablename__ = "fuel_transactions"

    __table_args__ = (
        Index("ix_fuel_transactions_tenant", "company_id", "mine_id"),
        Index(
            "ix_fuel_transactions_tenant_time",
            "company_id", "mine_id", "occurred_at",
        ),
        Index(
            "ix_fuel_transactions_equipment_time",
            "equipment_id", "occurred_at",
        ),
        # Phase 5: a fill saved offline is sent once, whatever the retries.
        UniqueConstraint("company_id", "mine_id", "client_ref", name="uq_fuel_transactions_client_ref"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # fill | delivery | transfer
    txn_type = Column(String(20), nullable=False, default="fill")

    occurred_at = Column(DateTime(timezone=True), nullable=False)

    equipment_id = Column(
        Integer,
        ForeignKey("equipment.id", ondelete="RESTRICT"),
        nullable=True,
    )

    # Source tank for fills and transfers, receiving tank for
    # deliveries.
    tank_id = Column(
        Integer,
        ForeignKey("fuel_tanks.id", ondelete="RESTRICT"),
        nullable=True,
    )

    dest_tank_id = Column(
        Integer,
        ForeignKey("fuel_tanks.id", ondelete="RESTRICT"),
        nullable=True,
    )

    litres = Column(Numeric(12, 1), nullable=False)

    hour_meter = Column(Numeric(12, 1), nullable=True)
    odometer = Column(Numeric(12, 1), nullable=True)

    # The attendant ticked "meter broken": the fill is kept but is
    # left out of litres-per-hour calculations.
    meter_broken = Column(Boolean, nullable=False, default=False)

    operator_ref = Column(String(120), nullable=True)

    # Delivery fields (Phase 2).
    supplier = Column(String(120), nullable=True)
    reference = Column(String(120), nullable=True)
    invoiced_l = Column(Numeric(12, 1), nullable=True)
    fuel_temperature_c = Column(Numeric(5, 1), nullable=True)
    vehicle_plate = Column(String(30), nullable=True)
    driver_name = Column(String(120), nullable=True)
    # Received litres = dip after − dip before (never the invoice).
    dip_before_id = Column(
        Integer,
        ForeignKey("fuel_tank_dips.id", ondelete="SET NULL"),
        nullable=True,
    )
    dip_after_id = Column(
        Integer,
        ForeignKey("fuel_tank_dips.id", ondelete="SET NULL"),
        nullable=True,
    )

    attendant_user_id = Column(Integer, nullable=True)
    attendant_name = Column(String(255), nullable=True)

    # web | phone | excel | api
    source = Column(String(20), nullable=False, default="web")

    import_batch_id = Column(Integer, nullable=True)

    # Phase 5: id made on the phone (offline queue) and the time the
    # attendant pressed Save there; late entry is judged from that time.
    client_ref = Column(String(64), nullable=True)
    recorded_at = Column(DateTime(timezone=True), nullable=True)

    # validated | needs_review | corrected | void
    status = Column(String(20), nullable=False, default="validated")

    # List of rule codes raised when the record was saved, e.g.
    # ["possible_duplicate", "late_entry"].
    flags = Column(JSON, nullable=False, default=list)

    note = Column(Text, nullable=True)

    created_by_user_id = Column(Integer, nullable=True)


class FuelTransactionRevision(Base):
    """
    Correction history. The first correction stores the original
    values in `before`, so nothing is ever lost.
    """

    __tablename__ = "fuel_transaction_revisions"

    __table_args__ = (
        Index(
            "ix_fuel_transaction_revisions_tenant",
            "company_id", "mine_id",
        ),
        Index(
            "ix_fuel_transaction_revisions_transaction",
            "transaction_id",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    transaction_id = Column(
        Integer,
        ForeignKey("fuel_transactions.id", ondelete="CASCADE"),
        nullable=False,
    )

    reason = Column(Text, nullable=False)
    before = Column(JSON, nullable=False)
    after = Column(JSON, nullable=False)

    changed_by_user_id = Column(Integer, nullable=True)
    changed_by_name = Column(String(255), nullable=True)

    changed_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class FuelTankDip(_Timestamps, Base):
    """A measured tank reading (inventory), kept apart from dispensing."""

    __tablename__ = "fuel_tank_dips"

    __table_args__ = (
        Index("ix_fuel_tank_dips_tenant", "company_id", "mine_id"),
        Index("ix_fuel_tank_dips_tank_time", "tank_id", "measured_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    tank_id = Column(
        Integer,
        ForeignKey("fuel_tanks.id", ondelete="RESTRICT"),
        nullable=False,
    )

    measured_at = Column(DateTime(timezone=True), nullable=False)

    dip_cm = Column(Numeric(8, 1), nullable=True)
    litres = Column(Numeric(12, 1), nullable=False)

    calibration_version = Column(Integer, nullable=True)

    water_found = Column(Boolean, nullable=False, default=False)

    measured_by_user_id = Column(Integer, nullable=True)
    measured_by_name = Column(String(255), nullable=True)

    # web | phone | excel | api
    source = Column(String(20), nullable=False, default="phone")

    note = Column(Text, nullable=True)

    # Phase 2: imported dips can be undone as a batch.
    import_batch_id = Column(Integer, nullable=True)
    is_void = Column(Boolean, nullable=False, default=False)


class FuelShiftClose(Base):
    """An attendant's end-of-shift balance and handover (board M6)."""

    __tablename__ = "fuel_shift_closes"

    __table_args__ = (
        Index("ix_fuel_shift_closes_tenant", "company_id", "mine_id"),
        Index("ix_fuel_shift_closes_attendant", "attendant_user_id", "closed_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    attendant_user_id = Column(Integer, nullable=True)
    attendant_name = Column(String(255), nullable=True)

    started_at = Column(DateTime(timezone=True), nullable=False)
    closed_at = Column(DateTime(timezone=True), nullable=False)

    handover_to_user_id = Column(Integer, nullable=True)
    handover_to_name = Column(String(255), nullable=True)

    # One entry per tank: opening, dispensed, receipts, transfers,
    # expected, closing, variance, variance_pct, pump meter readings.
    lines = Column(JSON, nullable=False)

    fills = Column(Integer, nullable=False, default=0)
    litres = Column(Numeric(12, 1), nullable=False, default=0)
    note = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class FuelImportBatch(Base):
    """One Excel/CSV import (board 07): kept whole, undone whole."""

    __tablename__ = "fuel_import_batches"

    __table_args__ = (
        Index("ix_fuel_import_batches_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # fills | deliveries | dips
    dataset = Column(String(20), nullable=False)
    filename = Column(String(255), nullable=False)

    # draft | imported | undone
    status = Column(String(20), nullable=False, default="draft")

    columns = Column(JSON, nullable=False)
    rows = Column(JSON, nullable=False)
    mapping = Column(JSON, nullable=True)
    options = Column(JSON, nullable=True)
    summary = Column(JSON, nullable=True)

    created_by_user_id = Column(Integer, nullable=True)
    created_by_name = Column(String(255), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    imported_at = Column(DateTime(timezone=True), nullable=True)
    undone_at = Column(DateTime(timezone=True), nullable=True)
    undone_by_name = Column(String(255), nullable=True)


class FuelImportAlias(Base):
    """A remembered match: a name used in a customer's file -> our ID."""

    __tablename__ = "fuel_import_aliases"

    __table_args__ = (
        UniqueConstraint(
            "company_id", "mine_id", "kind", "raw_value",
            name="uq_fuel_import_aliases_tenant_value",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # equipment | tank
    kind = Column(String(20), nullable=False)
    raw_value = Column(String(120), nullable=False)
    target_id = Column(Integer, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


ANOMALY_KINDS = (
    "stock_variance",
    "lph_above_baseline",
    "possible_duplicate",
    "meter_problem",
    "delivery_difference",
    "late_entry",
    "missing_dip",
)

ANOMALY_STATUSES = ("open", "investigating", "closed")


class FuelAnomaly(Base):
    """Something that looks wrong (board 05) and how it was closed (board 11).

    Detection upserts by `key`, so running it again never duplicates a
    case. Titles are stored as a kind plus numbers (`params`) and
    translated in the browser; no person is named in them.
    """

    __tablename__ = "fuel_anomalies"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "key", name="uq_fuel_anomalies_tenant_key"),
        Index("ix_fuel_anomalies_tenant_status", "company_id", "mine_id", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    kind = Column(String(30), nullable=False)
    key = Column(String(120), nullable=False)
    severity = Column(String(10), nullable=False, default="medium")  # high | medium | low
    status = Column(String(20), nullable=False, default="open")

    # equipment | tank | transaction | day
    subject_type = Column(String(20), nullable=False)
    subject_id = Column(Integer, nullable=True)
    subject_code = Column(String(60), nullable=True)

    params = Column(JSON, nullable=False, default=dict)
    evidence = Column(JSON, nullable=False, default=dict)
    est_litres = Column(Numeric(12, 1), nullable=True)
    est_cost = Column(Numeric(14, 0), nullable=True)
    rule = Column(String(60), nullable=False)

    first_day = Column(Date, nullable=False)
    detected_at = Column(DateTime(timezone=True), nullable=False)
    last_seen_at = Column(DateTime(timezone=True), nullable=False)

    # explained | dismissed | resolved (record corrected, condition gone)
    close_kind = Column(String(20), nullable=True)
    close_reason = Column(String(40), nullable=True)
    close_note = Column(Text, nullable=True)
    evidence_refs = Column(JSON, nullable=True)
    closed_by_id = Column(Integer, nullable=True)
    closed_by_name = Column(String(255), nullable=True)
    closed_at = Column(DateTime(timezone=True), nullable=True)

    # team | restricted (Mine Manager and above only)
    visibility = Column(String(20), nullable=False, default="team")
    history = Column(JSON, nullable=False, default=list)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class FuelMonthlyPlan(Base):
    """Planned litres for a month, entered by an administrator."""

    __tablename__ = "fuel_monthly_plans"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "month", name="uq_fuel_monthly_plans_tenant_month"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    month = Column(Date, nullable=False)  # first day of the month
    litres = Column(Numeric(14, 1), nullable=False)
    set_by_name = Column(String(255), nullable=True)
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


ACTION_STATUSES = ("assigned", "in_progress", "measuring", "verified", "cancelled")
SAVINGS_TYPES = ("fuel_rate", "one_off", "none")


class FuelAction(Base):
    """Who fixes what, and the saving it brought (board 06).

    A `fuel_rate` saving is measured from fills: the unit's L/h in the 14
    days before the work started against its L/h after the work was done
    (at least 7 days of fills), times the hours run after. It counts only
    once a manager signs it off.
    """

    __tablename__ = "fuel_actions"

    __table_args__ = (
        Index("ix_fuel_actions_tenant_status", "company_id", "mine_id", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    title = Column(String(300), nullable=False)
    description = Column(Text, nullable=True)
    anomaly_id = Column(Integer, ForeignKey("fuel_anomalies.id", ondelete="SET NULL"), nullable=True)

    # equipment | tank | transaction | day | none
    subject_type = Column(String(20), nullable=False, default="none")
    subject_id = Column(Integer, nullable=True)
    subject_code = Column(String(60), nullable=True)

    owner_user_id = Column(Integer, nullable=True)
    owner_name = Column(String(255), nullable=True)
    owner_team = Column(String(120), nullable=True)
    due_date = Column(Date, nullable=True)

    status = Column(String(20), nullable=False, default="assigned")
    savings_type = Column(String(20), nullable=False, default="none")
    expected_litres_month = Column(Numeric(12, 1), nullable=True)
    expected_cost = Column(Numeric(14, 0), nullable=True)
    expected_period = Column(String(10), nullable=True)  # month | one_off

    started_on = Column(Date, nullable=True)
    done_on = Column(Date, nullable=True)
    measurement = Column(JSON, nullable=True)

    verified_litres = Column(Numeric(12, 1), nullable=True)
    verified_cost = Column(Numeric(14, 0), nullable=True)
    verified_by_id = Column(Integer, nullable=True)
    verified_by_name = Column(String(255), nullable=True)
    verified_at = Column(DateTime(timezone=True), nullable=True)

    note = Column(Text, nullable=True)
    history = Column(JSON, nullable=False, default=list)
    executive_action_id = Column(Integer, nullable=True)

    created_by_id = Column(Integer, nullable=True)
    created_by_name = Column(String(255), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class FuelEmailLog(Base):
    """Every morning email, monthly PDF and alert sent (or skipped)."""

    __tablename__ = "fuel_email_log"

    __table_args__ = (
        Index("ix_fuel_email_log_tenant_kind", "company_id", "mine_id", "kind", "period_key"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("company_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mine_id = Column(
        Integer,
        ForeignKey("mine_settings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # morning | monthly | alert | test
    kind = Column(String(20), nullable=False)
    period_key = Column(String(40), nullable=False)
    automatic = Column(Boolean, nullable=False, default=True)
    recipients = Column(Integer, nullable=False, default=0)
    # sent | failed | skipped
    status = Column(String(20), nullable=False)
    error = Column(String(500), nullable=True)
    sent_by_name = Column(String(255), nullable=True)
    sent_at = Column(DateTime(timezone=True), nullable=False)


class FuelFeedKey(Base):
    """A key a dispenser controller, tank gauge or bridge uses to push data.

    Only a SHA-256 hash is stored; the key itself is shown once."""

    __tablename__ = "fuel_feed_keys"

    __table_args__ = (
        UniqueConstraint("key_hash", name="uq_fuel_feed_keys_hash"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("company_settings.id", ondelete="RESTRICT"), nullable=False)
    mine_id = Column(Integer, ForeignKey("mine_settings.id", ondelete="RESTRICT"), nullable=False)
    name = Column(String(120), nullable=False)
    key_prefix = Column(String(16), nullable=False)
    key_hash = Column(String(64), nullable=False)
    created_by_name = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)


class FuelFeedEvent(Base):
    """One item received from a feed or connector; makes pushing twice safe."""

    __tablename__ = "fuel_feed_events"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "source", "kind", "external_id", name="uq_fuel_feed_events_external"),
        Index("ix_fuel_feed_events_tenant_time", "company_id", "mine_id", "received_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("company_settings.id", ondelete="RESTRICT"), nullable=False)
    mine_id = Column(Integer, ForeignKey("mine_settings.id", ondelete="RESTRICT"), nullable=False)
    source = Column(String(60), nullable=False)        # feed key name or "wialon"
    kind = Column(String(20), nullable=False)          # fill | tank_level | telematics
    external_id = Column(String(120), nullable=False)
    status = Column(String(20), nullable=False)        # accepted | rejected
    reason = Column(String(200), nullable=True)
    record_type = Column(String(20), nullable=True)    # transaction | dip | reading
    record_id = Column(Integer, nullable=True)
    payload = Column(JSON, nullable=True)
    received_at = Column(DateTime(timezone=True), nullable=False)


class FuelTelematicsReading(Base):
    """Engine hours, odometer and fuel level for a machine at a time."""

    __tablename__ = "fuel_telematics_readings"

    __table_args__ = (
        Index("ix_fuel_telematics_unit_time", "company_id", "mine_id", "equipment_id", "at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("company_settings.id", ondelete="RESTRICT"), nullable=False)
    mine_id = Column(Integer, ForeignKey("mine_settings.id", ondelete="RESTRICT"), nullable=False)
    equipment_id = Column(Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False)
    at = Column(DateTime(timezone=True), nullable=False)
    engine_hours = Column(Numeric(12, 1), nullable=True)
    odometer_km = Column(Numeric(12, 1), nullable=True)
    fuel_level_l = Column(Numeric(12, 1), nullable=True)
    source = Column(String(20), nullable=False)        # wialon | feed
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class FuelConnector(Base):
    """A telematics connection for a mine (Wialon). The token is encrypted."""

    __tablename__ = "fuel_connectors"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "kind", name="uq_fuel_connectors_tenant_kind"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("company_settings.id", ondelete="RESTRICT"), nullable=False)
    mine_id = Column(Integer, ForeignKey("mine_settings.id", ondelete="RESTRICT"), nullable=False)
    kind = Column(String(20), nullable=False)          # wialon
    host = Column(String(255), nullable=True)
    match_by = Column(String(10), nullable=False, default="name")  # name | id
    fuel_sensor = Column(String(120), nullable=True)
    token_encrypted = Column(Text, nullable=True)
    enabled = Column(Boolean, nullable=False, default=True)
    status = Column(String(20), nullable=False, default="new")     # new | ok | error
    last_sync_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(String(300), nullable=True)
    updated_by_name = Column(String(255), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
