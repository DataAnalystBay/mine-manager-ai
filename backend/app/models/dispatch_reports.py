"""
Mine Dispatch data model, Phase D4: shift report, checker shift close,
handover notes, alerts and the email send log (migration DM3b).
Tech plan section 2.4.

Same conventions as app/models/dispatch.py. An approved report keeps a
frozen snapshot; later changes are listed beside it, never written into
it.
"""

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.sql import func

from app.database import Base
from app.models.dispatch import _Tenant, _Timestamps


REPORT_STATUSES = ("draft", "approved", "returned")

ALERT_STATUSES = ("active", "acknowledged", "cleared")

# What happened to an alert's email: not_needed (no email channel),
# pending, sent, skipped (mail not configured or nobody to send to),
# failed (retried next run), suppressed (same issue notified within the
# repeat limit).
ALERT_NOTIFY_STATES = ("not_needed", "pending", "sent", "skipped", "failed", "suppressed")

EMAIL_KINDS = ("morning", "report", "alert", "test")

HANDOVER_ROLES = ("supervisor", "dispatcher", "checker", "driver")


class DispatchShiftClose(_Tenant, Base):
    """The checker's end-of-shift summary for one loading unit (phone M3)."""

    __tablename__ = "dispatch_shift_closes"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "client_uuid", name="uq_dispatch_shift_closes_tenant_client_uuid"),
        Index("ix_dispatch_shift_closes_shift", "company_id", "mine_id", "shift_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    shift_id = Column(Integer, ForeignKey("dispatch_shifts.id", ondelete="RESTRICT"), nullable=False)
    loader_equipment_id = Column(Integer, ForeignKey("equipment.id", ondelete="RESTRICT"), nullable=False)
    checker_user_id = Column(Integer, nullable=True)
    checker_name = Column(String(255), nullable=True)
    submitted_at = Column(DateTime(timezone=True), nullable=False)
    # {"<truck id>": loads counted on the phone}
    counts = Column(JSON, nullable=False, default=dict)
    # Server loads at the moment of closing, for comparison.
    server_counts = Column(JSON, nullable=False, default=dict)
    confirmed = Column(Boolean, nullable=False, default=False)
    device_id = Column(String(64), nullable=True)
    client_uuid = Column(String(64), nullable=True)


class DispatchHandoverNote(_Tenant, Base):
    """A note for the next shift, from the supervisor, dispatcher, checker or driver."""

    __tablename__ = "dispatch_handover_notes"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "client_uuid", name="uq_dispatch_handover_notes_tenant_client_uuid"),
        Index("ix_dispatch_handover_notes_shift", "company_id", "mine_id", "shift_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    shift_id = Column(Integer, ForeignKey("dispatch_shifts.id", ondelete="RESTRICT"), nullable=False)
    author_user_id = Column(Integer, nullable=True)
    author_name = Column(String(255), nullable=True)
    # supervisor | dispatcher | checker | driver
    author_role = Column(String(20), nullable=False)
    equipment_id = Column(Integer, ForeignKey("equipment.id", ondelete="SET NULL"), nullable=True)
    text = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    client_uuid = Column(String(64), nullable=True)


class DispatchShiftReport(_Tenant, _Timestamps, Base):
    """
    One row per shift report (board 07). Approval freezes `snapshot`;
    a change after approval sets `changed_after_approval` and is listed
    in `changes`, while the snapshot stays as approved.
    """

    __tablename__ = "dispatch_shift_reports"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "shift_id", name="uq_dispatch_shift_reports_tenant_shift"),
    )

    id = Column(Integer, primary_key=True, index=True)
    shift_id = Column(Integer, ForeignKey("dispatch_shifts.id", ondelete="RESTRICT"), nullable=False)

    # draft | approved | returned
    status = Column(String(20), nullable=False, default="draft")
    snapshot = Column(JSON, nullable=True)

    approved_by_user_id = Column(Integer, nullable=True)
    approved_by_name = Column(String(255), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)

    returned_reason = Column(Text, nullable=True)
    returned_by_name = Column(String(255), nullable=True)
    returned_at = Column(DateTime(timezone=True), nullable=True)

    changed_after_approval = Column(Boolean, nullable=False, default=False)
    # [{"type": "trip"|"delay", "id", "revision_id", "at"}]
    changes = Column(JSON, nullable=False, default=list)

    emailed_at = Column(DateTime(timezone=True), nullable=True)


class DispatchAlert(_Tenant, Base):
    """
    One alert: a rule's condition for one subject in one shift. Raised
    when the condition starts, cleared when it ends; a new row if it
    starts again.
    """

    __tablename__ = "dispatch_alerts"

    __table_args__ = (
        Index("ix_dispatch_alerts_tenant_status", "company_id", "mine_id", "status"),
        Index("ix_dispatch_alerts_dedupe", "company_id", "mine_id", "dedupe_key"),
    )

    id = Column(Integer, primary_key=True, index=True)
    rule_key = Column(String(40), nullable=False)
    shift_id = Column(Integer, ForeignKey("dispatch_shifts.id", ondelete="SET NULL"), nullable=True)

    # equipment | trip | delay | device | shift
    subject_type = Column(String(20), nullable=False)
    subject_id = Column(String(64), nullable=False)
    subject_label = Column(String(120), nullable=True)
    dedupe_key = Column(String(200), nullable=False)

    severity = Column(String(20), nullable=False, default="warning")
    # The numbers behind the alert, e.g. {"minutes": 18, "limit": 10}.
    payload = Column(JSON, nullable=False, default=dict)

    raised_at = Column(DateTime(timezone=True), nullable=False)
    last_seen_at = Column(DateTime(timezone=True), nullable=False)
    cleared_at = Column(DateTime(timezone=True), nullable=True)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    acknowledged_by_user_id = Column(Integer, nullable=True)
    acknowledged_by_name = Column(String(255), nullable=True)

    # active | acknowledged | cleared
    status = Column(String(20), nullable=False, default="active")

    notify_status = Column(String(20), nullable=False, default="not_needed")
    last_notified_at = Column(DateTime(timezone=True), nullable=True)


class DispatchEmailLog(_Tenant, Base):
    """Every Dispatch email attempt. Automatic sends are looked up here so a run never sends twice."""

    __tablename__ = "dispatch_email_log"

    __table_args__ = (
        Index("ix_dispatch_email_log_tenant_kind", "company_id", "mine_id", "kind", "period_key"),
    )

    id = Column(Integer, primary_key=True, index=True)
    # morning | report | alert | test
    kind = Column(String(20), nullable=False)
    # The local date for "morning", the shift id for "report", the alert id for "alert".
    period_key = Column(String(40), nullable=False)
    automatic = Column(Boolean, nullable=False, default=True)
    recipients = Column(Integer, nullable=False, default=0)
    # sent | skipped | failed
    status = Column(String(20), nullable=False)
    error = Column(String(500), nullable=True)
    subject = Column(String(255), nullable=True)
    sent_by_name = Column(String(255), nullable=True)
    sent_at = Column(DateTime(timezone=True), nullable=False)
