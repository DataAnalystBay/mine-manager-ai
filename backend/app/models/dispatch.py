"""
Mine Dispatch data model, Phase D1: settings and master data.

Tech plan: docs/dispatch/DISPATCH_TECH_PLAN_V1.md, section 2.1.

Conventions (same as Fuel):
- every table is scoped by company_id + mine_id
- times are UTC (timestamptz); site-local time only for display and
  for working out shift boundaries
- people are stored as a user id plus a name snapshot, no FK to users
- enum-like values are short strings checked in code and schemas
- nothing is hard-deleted: master data is deactivated, a wrong load
  factor is voided with a reason

Equipment is NOT here: Dispatch uses the shared `equipment` registry
(dispatch_role, nominal_payload_t, has_driver_phone).

Shifts, plans, assignments, trips and delays follow in Phase D2.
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
    Time,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from app.database import Base


MATERIAL_KINDS = ("ore", "waste", "other")

POINT_KINDS = ("load", "dump", "fuel", "workshop", "other")

POINT_STATUSES = ("active", "preparing", "inactive")

DELAY_CATEGORIES = ("technical", "operating", "planned")

# Who may record a delay reason. "system" = computed from the load log.
DELAY_RECORDERS = ("checker", "driver", "dispatcher", "supervisor", "system", "any")

ALERT_RULE_KEYS = (
    "loader_no_trucks",
    "too_many_trucks",
    "long_queue",
    "open_trip",
    "breakdown_not_accepted",
    "long_breakdown",
    "long_refuel",
    "checker_silent",
    "low_forecast",
    "speeding",
)

ALERT_SEVERITIES = ("critical", "warning", "info", "watch")

ALERT_CHANNELS = ("board", "sound", "email", "sms")

# Roles an alert can go to (Dispatch roles, lower case).
ALERT_RECIPIENTS = (
    "dispatcher",
    "superintendent",
    "mine manager",
    "general manager",
    "maintenance lead",
    "safety officer",
)


class _Tenant:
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


class DispatchSettings(_Tenant, _Timestamps, Base):
    """One row per site: the defaults Setup edits (board 08)."""

    __tablename__ = "dispatch_settings"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", name="uq_dispatch_settings_tenant"),
    )

    id = Column(Integer, primary_key=True, index=True)

    timezone = Column(String(50), nullable=False, default="Asia/Ulaanbaatar")

    # The checker can undo a tap for this long; then the dispatcher corrects.
    checker_undo_minutes = Column(Integer, nullable=False, default=2)

    # Same truck at the same loader sooner than this = possible duplicate.
    min_load_interval_min = Column(Numeric(5, 1), nullable=False, default=3.0)

    # Window for matching a phone load with a dispatcher radio trip.
    radio_match_window_min = Column(Integer, nullable=False, default=5)

    report_approval_minutes = Column(Integer, nullable=False, default=30)
    # Roles that may approve or return the shift report (open question D8).
    # Null = the default: Superintendent and above. Added by DM3b.
    report_approver_roles = Column(JSON, nullable=True)

    morning_email_enabled = Column(Boolean, nullable=False, default=False)
    morning_email_time = Column(String(5), nullable=False, default="08:15")
    # Roles that receive the morning email, e.g. ["mine manager", "general manager"].
    morning_email_roles = Column(JSON, nullable=True)

    # An alert notifies at most once per this many minutes per issue.
    alert_repeat_minutes = Column(Integer, nullable=False, default=15)

    crew_rotation_days = Column(Integer, nullable=False, default=14)
    crew_rotation_anchor = Column(Date, nullable=True)

    report_language = Column(String(5), nullable=False, default="mn")


class DispatchShiftPattern(_Tenant, _Timestamps, Base):
    """A shift in the site's day, e.g. day 08:00–20:00, night 20:00–08:00."""

    __tablename__ = "dispatch_shift_patterns"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "code", name="uq_dispatch_shift_patterns_tenant_code"),
        Index("ix_dispatch_shift_patterns_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(30), nullable=False)
    name = Column(String(120), nullable=False)
    name_en = Column(String(120), nullable=True)

    # Site-local times. end <= start means the shift crosses midnight.
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)

    sort = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)


class DispatchCrew(_Tenant, _Timestamps, Base):
    """A crew that works shifts in rotation (A, B)."""

    __tablename__ = "dispatch_crews"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "code", name="uq_dispatch_crews_tenant_code"),
        Index("ix_dispatch_crews_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(30), nullable=False)
    name = Column(String(120), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)


class DispatchMaterial(_Tenant, _Timestamps, Base):
    """A material that is loaded and hauled (fluorspar ore, waste)."""

    __tablename__ = "dispatch_materials"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "code", name="uq_dispatch_materials_tenant_code"),
        Index("ix_dispatch_materials_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(30), nullable=False)
    name = Column(String(120), nullable=False)
    name_en = Column(String(120), nullable=True)

    # ore | waste | other
    kind = Column(String(20), nullable=False, default="other")

    is_active = Column(Boolean, nullable=False, default=True)


class DispatchLoadFactor(_Tenant, Base):
    """
    Nominal tonnes per trip for a material and truck model, from a date.

    Measurement rule: the factor for a trip is the one with the latest
    valid_from on or before the trip's local load date. A new value is
    a new row; rows are never edited, so tonnes already recorded never
    change. A wrong row is voided with a reason.
    """

    __tablename__ = "dispatch_load_factors"

    # One active (non-void) row per material, truck model and date is
    # enforced in the service: a voided row may be re-entered.
    __table_args__ = (
        Index("ix_dispatch_load_factors_tenant", "company_id", "mine_id"),
        Index("ix_dispatch_load_factors_lookup", "material_id", "truck_model", "valid_from"),
    )

    id = Column(Integer, primary_key=True, index=True)

    material_id = Column(
        Integer,
        ForeignKey("dispatch_materials.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # Matches equipment.model, e.g. "MT86".
    truck_model = Column(String(120), nullable=False)

    tonnes = Column(Numeric(8, 2), nullable=False)

    # Site-local date the factor applies from.
    valid_from = Column(Date, nullable=False)

    # Where the number came from, e.g. "Trial weighing, 20 trips".
    source = Column(String(255), nullable=True)
    sample_trips = Column(Integer, nullable=True)

    created_by_user_id = Column(Integer, nullable=True)
    created_by_name = Column(String(255), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    is_void = Column(Boolean, nullable=False, default=False)
    void_reason = Column(Text, nullable=True)
    voided_by_name = Column(String(255), nullable=True)
    voided_at = Column(DateTime(timezone=True), nullable=True)


class DispatchPoint(_Tenant, _Timestamps, Base):
    """A load point (block, bench), dump point (crusher, dump) or service point."""

    __tablename__ = "dispatch_points"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "code", name="uq_dispatch_points_tenant_code"),
        Index("ix_dispatch_points_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)

    # load | dump | fuel | workshop | other
    kind = Column(String(20), nullable=False)

    code = Column(String(50), nullable=False)
    name = Column(String(120), nullable=False)

    # Bench elevation, e.g. "+1280".
    bench = Column(String(30), nullable=True)

    # Material ids allowed here; null = any material.
    allowed_material_ids = Column(JSON, nullable=True)

    # Capacity, e.g. the crusher's 180 t/h; null when not limiting.
    capacity_tph = Column(Numeric(8, 1), nullable=True)

    # active | preparing | inactive
    status = Column(String(20), nullable=False, default="active")

    # Free note shown in Setup, e.g. "East side 85% full".
    status_note = Column(String(255), nullable=True)

    # Overrides the site setting for the duplicate-load check.
    min_load_interval_min = Column(Numeric(5, 1), nullable=True)

    # Schematic position on the pit diagram (board 09), not to scale.
    diagram_x = Column(Numeric(7, 2), nullable=True)
    diagram_y = Column(Numeric(7, 2), nullable=True)

    # Phase 2 (GPS).
    lat = Column(Numeric(10, 7), nullable=True)
    lon = Column(Numeric(10, 7), nullable=True)


class DispatchRoute(_Tenant, _Timestamps, Base):
    """A haul route between two points, with the cycle limits used for review."""

    __tablename__ = "dispatch_routes"

    __table_args__ = (
        UniqueConstraint(
            "company_id", "mine_id", "from_point_id", "to_point_id", "code",
            name="uq_dispatch_routes_tenant_points_code",
        ),
        Index("ix_dispatch_routes_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)

    # Road name, e.g. "Зам №1".
    code = Column(String(50), nullable=False)
    name = Column(String(120), nullable=True)

    from_point_id = Column(
        Integer,
        ForeignKey("dispatch_points.id", ondelete="RESTRICT"),
        nullable=False,
    )
    to_point_id = Column(
        Integer,
        ForeignKey("dispatch_points.id", ondelete="RESTRICT"),
        nullable=False,
    )

    distance_km = Column(Numeric(6, 2), nullable=True)

    # Load-to-load cycles outside these limits go to review (board 04).
    cycle_min_minutes = Column(Numeric(6, 1), nullable=True)
    cycle_max_minutes = Column(Numeric(6, 1), nullable=True)

    is_active = Column(Boolean, nullable=False, default=True)


class DispatchDelayReason(_Tenant, _Timestamps, Base):
    """A delay reason with its category (time model) and who may record it."""

    __tablename__ = "dispatch_delay_reasons"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "code", name="uq_dispatch_delay_reasons_tenant_code"),
        Index("ix_dispatch_delay_reasons_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(50), nullable=False)
    name = Column(String(120), nullable=False)
    name_en = Column(String(120), nullable=True)

    # technical | operating | planned
    category = Column(String(20), nullable=False)

    # e.g. ["checker", "driver", "dispatcher"]; ["system"] when computed.
    recorded_by = Column(JSON, nullable=False, default=list)

    # Queue and waiting-for-truck: worked out from the load log, never typed.
    is_computed = Column(Boolean, nullable=False, default=False)

    notify_maintenance = Column(Boolean, nullable=False, default=False)

    # "Other" needs a note.
    note_required = Column(Boolean, nullable=False, default=False)

    sort = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)


class DispatchAlertRule(_Tenant, _Timestamps, Base):
    """
    Thresholds, recipients and channels for one alert rule type.
    The rule logic is code (Phase D4); Setup edits only these values.
    """

    __tablename__ = "dispatch_alert_rules"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "rule_key", name="uq_dispatch_alert_rules_tenant_key"),
        Index("ix_dispatch_alert_rules_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)

    rule_key = Column(String(40), nullable=False)

    # Thresholds, e.g. {"minutes": 5} or {"match_factor": 1.2, "minutes": 10}.
    params = Column(JSON, nullable=False, default=dict)

    # critical | warning | info | watch
    severity = Column(String(20), nullable=False, default="warning")

    recipient_roles = Column(JSON, nullable=False, default=list)
    # Extra addresses for people without an app role (maintenance lead,
    # safety officer); emailed with the roles. Added by DM3c (D5-2).
    recipient_emails = Column(JSON, nullable=True)

    # board | sound | email | sms
    channels = Column(JSON, nullable=False, default=list)

    # null, or "gps" for rules that need GPS (Phase 2).
    requires = Column(String(20), nullable=True)

    is_active = Column(Boolean, nullable=False, default=True)
