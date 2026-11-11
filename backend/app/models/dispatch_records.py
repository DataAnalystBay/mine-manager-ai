"""
Mine Dispatch data model, Phase D2: shifts, plans, assignments, trips,
delays and phone sync. Tech plan section 2.2–2.4.

Same conventions as app/models/dispatch.py. Nothing is hard-deleted:
trips and delays are voided, corrections keep the original in a
revision table.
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
from app.models.dispatch import _Tenant, _Timestamps


SHIFT_STATUSES = ("planned", "active", "closed", "approved")

PLAN_STATUSES = ("draft", "published", "superseded")

PLAN_ITEM_KINDS = ("planned_delay", "blast", "note")

ASSIGNMENT_SOURCES = ("plan", "dispatcher", "suggestion")

TRIP_SOURCES = ("checker_phone", "driver_phone", "dispatcher_radio", "excel", "gps", "api")

TRIP_LIFECYCLES = ("open", "closed")

RECORD_STATUSES = ("validated", "needs_review", "corrected", "void")

DELAY_SOURCES = ("checker_phone", "driver_phone", "dispatcher_radio", "excel", "plan")

SYNC_RESULTS = ("accepted", "duplicate", "conflict", "rejected")

CONFLICT_KINDS = ("assignment_mismatch", "possible_duplicate", "after_approval", "target_changed")


class DispatchShift(_Tenant, _Timestamps, Base):
    """One shift instance: a pattern on a date, with its crew and status."""

    __tablename__ = "dispatch_shifts"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "pattern_id", "shift_date", name="uq_dispatch_shifts_tenant_pattern_date"),
        Index("ix_dispatch_shifts_tenant", "company_id", "mine_id"),
        Index("ix_dispatch_shifts_time", "company_id", "mine_id", "starts_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    pattern_id = Column(Integer, ForeignKey("dispatch_shift_patterns.id", ondelete="RESTRICT"), nullable=False)
    crew_id = Column(Integer, ForeignKey("dispatch_crews.id", ondelete="RESTRICT"), nullable=True)

    # Site-local date the shift starts on.
    shift_date = Column(Date, nullable=False)
    starts_at = Column(DateTime(timezone=True), nullable=False)
    ends_at = Column(DateTime(timezone=True), nullable=False)

    # planned | active | closed | approved
    status = Column(String(20), nullable=False, default="planned")

    supervisor_user_id = Column(Integer, nullable=True)
    supervisor_name = Column(String(255), nullable=True)
    dispatcher_user_id = Column(Integer, nullable=True)
    dispatcher_name = Column(String(255), nullable=True)


class DispatchShiftPlan(_Tenant, _Timestamps, Base):
    """A version of a shift's plan. Reopening starts a new draft version."""

    __tablename__ = "dispatch_shift_plans"

    __table_args__ = (
        UniqueConstraint("shift_id", "version", name="uq_dispatch_shift_plans_shift_version"),
        Index("ix_dispatch_shift_plans_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    shift_id = Column(Integer, ForeignKey("dispatch_shifts.id", ondelete="RESTRICT"), nullable=False)
    version = Column(Integer, nullable=False, default=1)

    # draft | published | superseded
    status = Column(String(20), nullable=False, default="draft")

    copied_from_plan_id = Column(Integer, nullable=True)
    saved_at = Column(DateTime(timezone=True), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    published_by_user_id = Column(Integer, nullable=True)
    published_by_name = Column(String(255), nullable=True)

    # Warnings raised when it was published.
    checks = Column(JSON, nullable=True)
    note = Column(Text, nullable=True)


class DispatchPlanLoader(_Tenant, Base):
    """One loading unit's line in a plan."""

    __tablename__ = "dispatch_plan_loaders"

    __table_args__ = (
        UniqueConstraint("plan_id", "loader_equipment_id", name="uq_dispatch_plan_loaders_plan_loader"),
        Index("ix_dispatch_plan_loaders_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    plan_id = Column(Integer, ForeignKey("dispatch_shift_plans.id", ondelete="CASCADE"), nullable=False)
    loader_equipment_id = Column(Integer, ForeignKey("equipment.id", ondelete="RESTRICT"), nullable=False)

    operator_name = Column(String(255), nullable=True)
    operator_user_id = Column(Integer, nullable=True)
    checker_user_id = Column(Integer, nullable=True)
    checker_name = Column(String(255), nullable=True)

    load_point_id = Column(Integer, ForeignKey("dispatch_points.id", ondelete="RESTRICT"), nullable=True)
    material_id = Column(Integer, ForeignKey("dispatch_materials.id", ondelete="RESTRICT"), nullable=True)
    dump_point_id = Column(Integer, ForeignKey("dispatch_points.id", ondelete="RESTRICT"), nullable=True)
    route_id = Column(Integer, ForeignKey("dispatch_routes.id", ondelete="RESTRICT"), nullable=True)

    planned_trips = Column(Integer, nullable=True)
    planned_loads_per_hour = Column(Numeric(6, 2), nullable=True)
    note = Column(Text, nullable=True)


class DispatchPlanTruck(_Tenant, Base):
    """A truck planned on a loading unit."""

    __tablename__ = "dispatch_plan_trucks"

    __table_args__ = (
        UniqueConstraint("plan_loader_id", "truck_equipment_id", name="uq_dispatch_plan_trucks_line_truck"),
        Index("ix_dispatch_plan_trucks_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    plan_loader_id = Column(Integer, ForeignKey("dispatch_plan_loaders.id", ondelete="CASCADE"), nullable=False)
    truck_equipment_id = Column(Integer, ForeignKey("equipment.id", ondelete="RESTRICT"), nullable=False)
    driver_name = Column(String(255), nullable=True)
    driver_user_id = Column(Integer, nullable=True)

    # E.g. back from repair at 16:30, not certain to be ready.
    uncertain = Column(Boolean, nullable=False, default=False)
    uncertain_note = Column(String(255), nullable=True)


class DispatchPlanItem(_Tenant, Base):
    """A planned delay, a blast or a note in a plan."""

    __tablename__ = "dispatch_plan_items"

    __table_args__ = (
        Index("ix_dispatch_plan_items_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    plan_id = Column(Integer, ForeignKey("dispatch_shift_plans.id", ondelete="CASCADE"), nullable=False)

    # planned_delay | blast | note
    kind = Column(String(20), nullable=False)
    reason_id = Column(Integer, ForeignKey("dispatch_delay_reasons.id", ondelete="RESTRICT"), nullable=True)
    starts_at = Column(DateTime(timezone=True), nullable=True)
    ends_at = Column(DateTime(timezone=True), nullable=True)

    # all | list
    scope = Column(String(10), nullable=False, default="all")
    equipment_ids = Column(JSON, nullable=True)
    text = Column(Text, nullable=True)


class DispatchAssignment(_Tenant, Base):
    """
    Where a truck actually is during a shift, effective-dated.
    Never updated in place: a move closes the current row and inserts a
    new one, so the history drives cycle grouping and sync conflicts.
    """

    __tablename__ = "dispatch_assignments"

    __table_args__ = (
        Index("ix_dispatch_assignments_tenant", "company_id", "mine_id"),
        Index("ix_dispatch_assignments_truck", "shift_id", "truck_equipment_id", "valid_from"),
    )

    id = Column(Integer, primary_key=True, index=True)
    shift_id = Column(Integer, ForeignKey("dispatch_shifts.id", ondelete="RESTRICT"), nullable=False)
    truck_equipment_id = Column(Integer, ForeignKey("equipment.id", ondelete="RESTRICT"), nullable=False)

    # Null = unassigned or not working.
    loader_equipment_id = Column(Integer, ForeignKey("equipment.id", ondelete="RESTRICT"), nullable=True)
    route_id = Column(Integer, ForeignKey("dispatch_routes.id", ondelete="RESTRICT"), nullable=True)
    material_id = Column(Integer, ForeignKey("dispatch_materials.id", ondelete="RESTRICT"), nullable=True)
    dump_point_id = Column(Integer, ForeignKey("dispatch_points.id", ondelete="RESTRICT"), nullable=True)

    valid_from = Column(DateTime(timezone=True), nullable=False)
    valid_to = Column(DateTime(timezone=True), nullable=True)

    # plan | dispatcher | suggestion
    source = Column(String(20), nullable=False, default="plan")
    suggestion_id = Column(Integer, nullable=True)
    reason = Column(Text, nullable=True)
    created_by_user_id = Column(Integer, nullable=True)
    created_by_name = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class DispatchTrip(_Tenant, _Timestamps, Base):
    """
    One haul trip. Starts at load; ends at dump or dispatcher
    confirmation. Nominal and weighed tonnes stay in separate columns
    and are never mixed.
    """

    __tablename__ = "dispatch_trips"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "client_uuid", name="uq_dispatch_trips_tenant_client_uuid"),
        Index("ix_dispatch_trips_tenant_shift", "company_id", "mine_id", "shift_id"),
        Index("ix_dispatch_trips_truck_time", "truck_equipment_id", "loaded_at"),
        Index("ix_dispatch_trips_loader_time", "loader_equipment_id", "loaded_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    shift_id = Column(Integer, ForeignKey("dispatch_shifts.id", ondelete="RESTRICT"), nullable=False)

    # Number within the shift, as shown in the trip log.
    seq = Column(Integer, nullable=False, default=1)

    truck_equipment_id = Column(Integer, ForeignKey("equipment.id", ondelete="RESTRICT"), nullable=False)
    loader_equipment_id = Column(Integer, ForeignKey("equipment.id", ondelete="RESTRICT"), nullable=False)
    load_point_id = Column(Integer, ForeignKey("dispatch_points.id", ondelete="RESTRICT"), nullable=True)
    material_id = Column(Integer, ForeignKey("dispatch_materials.id", ondelete="RESTRICT"), nullable=False)
    dump_point_id = Column(Integer, ForeignKey("dispatch_points.id", ondelete="RESTRICT"), nullable=True)
    route_id = Column(Integer, ForeignKey("dispatch_routes.id", ondelete="RESTRICT"), nullable=True)
    driver_name = Column(String(255), nullable=True)
    driver_user_id = Column(Integer, nullable=True)

    # The assignment valid at load time; null if none.
    assignment_id = Column(Integer, ForeignKey("dispatch_assignments.id", ondelete="SET NULL"), nullable=True)

    loaded_at = Column(DateTime(timezone=True), nullable=False)
    dumped_at = Column(DateTime(timezone=True), nullable=True)

    # dump | dispatcher_confirm | gps; null while open.
    closed_by = Column(String(30), nullable=True)
    # open | closed
    lifecycle = Column(String(10), nullable=False, default="open")

    # Null with the flag no_load_factor when no factor is set: never 0.
    nominal_t = Column(Numeric(10, 2), nullable=True)
    load_factor_id = Column(Integer, ForeignKey("dispatch_load_factors.id", ondelete="RESTRICT"), nullable=True)

    # Phase 2 (scales); always null in the MVP.
    weighed_t = Column(Numeric(10, 2), nullable=True)
    weighed_source = Column(String(30), nullable=True)
    weighed_at = Column(DateTime(timezone=True), nullable=True)

    source = Column(String(20), nullable=False, default="dispatcher_radio")
    recorded_by_user_id = Column(Integer, nullable=True)
    recorded_by_name = Column(String(255), nullable=True)
    device_id = Column(String(64), nullable=True)
    client_uuid = Column(String(64), nullable=True)
    # Raw phone clock, kept even when the time was adjusted.
    device_loaded_at = Column(DateTime(timezone=True), nullable=True)
    received_at = Column(DateTime(timezone=True), nullable=True)
    import_batch_id = Column(Integer, nullable=True)

    # validated | needs_review | corrected | void
    status = Column(String(20), nullable=False, default="validated")
    flags = Column(JSON, nullable=False, default=list)
    note = Column(Text, nullable=True)

    # Derived, never typed: recomputed on insert, correct and void.
    prev_trip_id = Column(Integer, nullable=True)
    cycle_min = Column(Numeric(7, 2), nullable=True)
    # A recorded delay of this truck falls inside the cycle (T14):
    # the cycle is left out of averages.
    cycle_spans_delay = Column(Boolean, nullable=False, default=False)


class DispatchTripEvent(_Tenant, Base):
    """Optional detail behind a trip (driver phone, GPS), for the cycle split."""

    __tablename__ = "dispatch_trip_events"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "client_uuid", name="uq_dispatch_trip_events_tenant_client_uuid"),
        Index("ix_dispatch_trip_events_tenant", "company_id", "mine_id"),
        Index("ix_dispatch_trip_events_truck_time", "truck_equipment_id", "at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("dispatch_trips.id", ondelete="SET NULL"), nullable=True)
    truck_equipment_id = Column(Integer, ForeignKey("equipment.id", ondelete="RESTRICT"), nullable=False)

    # arrive_loader | load_start | loaded | depart_loader | arrive_dump | dumped
    kind = Column(String(20), nullable=False)
    at = Column(DateTime(timezone=True), nullable=False)
    # driver_phone | gps
    source = Column(String(20), nullable=False)
    client_uuid = Column(String(64), nullable=True)


class DispatchTripRevision(_Tenant, Base):
    """Correction history: the first revision keeps the original values."""

    __tablename__ = "dispatch_trip_revisions"

    __table_args__ = (
        Index("ix_dispatch_trip_revisions_tenant", "company_id", "mine_id"),
        Index("ix_dispatch_trip_revisions_trip", "trip_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("dispatch_trips.id", ondelete="CASCADE"), nullable=False)
    reason = Column(Text, nullable=False)
    before = Column(JSON, nullable=False)
    after = Column(JSON, nullable=False)
    changed_by_user_id = Column(Integer, nullable=True)
    changed_by_name = Column(String(255), nullable=True)
    changed_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # web | phone_undo | sync_resolution | import_undo
    channel = Column(String(20), nullable=False, default="web")


class DispatchDelay(_Tenant, _Timestamps, Base):
    """A recorded delay of one machine. Queue and waiting are computed, not stored."""

    __tablename__ = "dispatch_delays"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "client_uuid", name="uq_dispatch_delays_tenant_client_uuid"),
        Index("ix_dispatch_delays_tenant_shift", "company_id", "mine_id", "shift_id"),
        Index("ix_dispatch_delays_equipment_time", "equipment_id", "started_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    shift_id = Column(Integer, ForeignKey("dispatch_shifts.id", ondelete="RESTRICT"), nullable=False)
    equipment_id = Column(Integer, ForeignKey("equipment.id", ondelete="RESTRICT"), nullable=False)

    # Shared by the rows of one "all equipment" entry, shown as one line.
    group_uuid = Column(String(64), nullable=True)

    reason_id = Column(Integer, ForeignKey("dispatch_delay_reasons.id", ondelete="RESTRICT"), nullable=False)
    # Snapshot, so a later change of the reason's category leaves history alone.
    category = Column(String(20), nullable=False)

    started_at = Column(DateTime(timezone=True), nullable=False)
    ended_at = Column(DateTime(timezone=True), nullable=True)

    source = Column(String(20), nullable=False, default="dispatcher_radio")
    recorded_by_user_id = Column(Integer, nullable=True)
    recorded_by_name = Column(String(255), nullable=True)
    device_id = Column(String(64), nullable=True)
    client_uuid = Column(String(64), nullable=True)

    status = Column(String(20), nullable=False, default="validated")
    flags = Column(JSON, nullable=False, default=list)
    note = Column(Text, nullable=True)

    maintenance_notified_at = Column(DateTime(timezone=True), nullable=True)
    maintenance_ack_at = Column(DateTime(timezone=True), nullable=True)
    maintenance_ack_by_name = Column(String(255), nullable=True)
    expected_ready_at = Column(DateTime(timezone=True), nullable=True)


class DispatchDelayRevision(_Tenant, Base):
    """Correction history for delays, same shape as trips."""

    __tablename__ = "dispatch_delay_revisions"

    __table_args__ = (
        Index("ix_dispatch_delay_revisions_tenant", "company_id", "mine_id"),
        Index("ix_dispatch_delay_revisions_delay", "delay_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    delay_id = Column(Integer, ForeignKey("dispatch_delays.id", ondelete="CASCADE"), nullable=False)
    reason = Column(Text, nullable=False)
    before = Column(JSON, nullable=False)
    after = Column(JSON, nullable=False)
    changed_by_user_id = Column(Integer, nullable=True)
    changed_by_name = Column(String(255), nullable=True)
    changed_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    channel = Column(String(20), nullable=False, default="web")


class DispatchDevice(_Tenant, _Timestamps, Base):
    """A phone that records for Dispatch; feeds the 'checker phone silent' rule."""

    __tablename__ = "dispatch_devices"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "device_id", name="uq_dispatch_devices_tenant_device"),
        Index("ix_dispatch_devices_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String(64), nullable=False)
    user_id = Column(Integer, nullable=True)
    user_name = Column(String(255), nullable=True)
    label = Column(String(120), nullable=True)
    app_version = Column(String(30), nullable=True)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)
    last_sync_at = Column(DateTime(timezone=True), nullable=True)
    pending_reported = Column(Integer, nullable=True)


class DispatchSyncOp(_Tenant, Base):
    """The idempotency log: each phone operation is applied exactly once."""

    __tablename__ = "dispatch_sync_ops"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "client_uuid", name="uq_dispatch_sync_ops_tenant_client_uuid"),
        Index("ix_dispatch_sync_ops_device", "company_id", "mine_id", "device_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    client_uuid = Column(String(64), nullable=False)
    device_id = Column(String(64), nullable=False)
    user_id = Column(Integer, nullable=True)
    seq = Column(Integer, nullable=False)
    op_type = Column(String(30), nullable=False)
    device_time = Column(DateTime(timezone=True), nullable=True)
    received_at = Column(DateTime(timezone=True), nullable=False)
    # accepted | conflict | rejected
    result = Column(String(20), nullable=False)
    response = Column(JSON, nullable=False)


class DispatchSyncConflict(_Tenant, Base):
    """Something the server will not resolve by itself."""

    __tablename__ = "dispatch_sync_conflicts"

    __table_args__ = (
        Index("ix_dispatch_sync_conflicts_tenant_status", "company_id", "mine_id", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    op_client_uuid = Column(String(64), nullable=False)
    device_id = Column(String(64), nullable=True)
    user_id = Column(Integer, nullable=True)
    record_type = Column(String(20), nullable=False)
    record_id = Column(Integer, nullable=True)

    # assignment_mismatch | possible_duplicate | after_approval | target_changed
    kind = Column(String(30), nullable=False)
    detail = Column(JSON, nullable=False)

    # open | resolved
    status = Column(String(10), nullable=False, default="open")
    # keep | other_truck | cancel
    resolution = Column(String(20), nullable=True)
    resolved_by_name = Column(String(255), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
