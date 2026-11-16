"""
Data Management (Phase 1, Data Foundation).

    data_sources          where each kind of data comes from, its owner,
                          and how often it should arrive
    data_batches          Bronze: every uploaded file, kept as received
    data_issues           Silver: what the checks found, row by row
    data_record_versions  Silver: the values a day had before each change,
                          so changes can be seen and undone
    data_email_log        every late-report email tried, so one is never
                          sent twice for the same report
    data_setup_steps      first-day setup steps a manager marked done by
                          hand (the others are worked out from the data)

The trusted (Gold) tables stay where they are: Core's *_daily tables and
each module's own records.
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
    String,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from app.database import Base


def _company():
    return Column(Integer, ForeignKey("company_settings.id", ondelete="RESTRICT"), nullable=False)


def _mine():
    return Column(Integer, ForeignKey("mine_settings.id", ondelete="RESTRICT"), nullable=False)


class DataSource(Base):
    __tablename__ = "data_sources"
    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "key", name="uq_data_sources_key"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = _company()
    mine_id = _mine()
    key = Column(String(60), nullable=False)            # core.production, fuel.fills, dispatch.trips ...
    owner_user_id = Column(Integer, nullable=True)
    owner_name = Column(String(255), nullable=True)
    expected = Column(String(20), nullable=False, default="daily")   # daily | monthly | none
    # When a report counts as late (v2): daily reports are due the next
    # day at due_time; monthly ones on due_day of the next month.
    due_time = Column(String(5), nullable=False, default="10:00", server_default="10:00")
    due_day = Column(Integer, nullable=False, default=5, server_default="5")
    alert_enabled = Column(Boolean, nullable=False, default=True, server_default="true")
    note = Column(String(300), nullable=True)
    updated_by_name = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class DataBatch(Base):
    __tablename__ = "data_batches"
    __table_args__ = (
        Index("ix_data_batches_tenant_dataset", "company_id", "mine_id", "dataset"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = _company()
    mine_id = _mine()
    dataset = Column(String(40), nullable=False)        # core.production ...
    channel = Column(String(20), nullable=False, default="wizard")   # wizard | upload (one-step Core upload)
    filename = Column(String(255), nullable=False)
    file_hash = Column(String(64), nullable=False)
    # draft -> checked -> published -> undone; "discarded" when dropped unpublished
    status = Column(String(20), nullable=False, default="draft")
    columns = Column(JSON, nullable=False)
    rows = Column(JSON, nullable=False)
    mapping = Column(JSON, nullable=True)
    options = Column(JSON, nullable=True)
    summary = Column(JSON, nullable=True)
    created_by_user_id = Column(Integer, nullable=True)
    created_by_name = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    checked_at = Column(DateTime(timezone=True), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    published_by_name = Column(String(255), nullable=True)
    undone_at = Column(DateTime(timezone=True), nullable=True)
    undone_by_name = Column(String(255), nullable=True)


class DataIssue(Base):
    __tablename__ = "data_issues"
    __table_args__ = (
        Index("ix_data_issues_tenant_status", "company_id", "mine_id", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = _company()
    mine_id = _mine()
    dataset = Column(String(40), nullable=False)
    batch_id = Column(Integer, ForeignKey("data_batches.id", ondelete="CASCADE"), nullable=True)
    record_date = Column(Date, nullable=True)
    row_number = Column(Integer, nullable=True)         # as in the file, header = row 1
    field = Column(String(60), nullable=True)
    rule = Column(String(40), nullable=False)
    severity = Column(String(10), nullable=False)       # error | warning
    params = Column(JSON, nullable=True)
    status = Column(String(20), nullable=False, default="open")   # open | accepted | fixed | ignored
    owner_name = Column(String(255), nullable=True)
    note = Column(String(500), nullable=True)
    resolved_by_name = Column(String(255), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class DataRecordVersion(Base):
    __tablename__ = "data_record_versions"
    __table_args__ = (
        Index("ix_data_record_versions_day", "company_id", "mine_id", "dataset", "record_date"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = _company()
    mine_id = _mine()
    dataset = Column(String(40), nullable=False)
    record_date = Column(Date, nullable=False)
    batch_id = Column(Integer, ForeignKey("data_batches.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(20), nullable=False)         # created | updated | restored | removed
    old_values = Column(JSON, nullable=True)            # None: the day did not exist
    new_values = Column(JSON, nullable=True)            # None: the day was removed
    changed_by_name = Column(String(255), nullable=True)
    changed_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    reason = Column(String(300), nullable=True)


class DataEmailLog(Base):
    __tablename__ = "data_email_log"
    __table_args__ = (
        Index("ix_data_email_log_period", "company_id", "mine_id", "source_key", "period_key"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = _company()
    mine_id = _mine()
    source_key = Column(String(60), nullable=False)
    period_key = Column(String(20), nullable=False)      # the first late report day (or month)
    recipients = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False)          # sent | skipped | failed
    error = Column(String(500), nullable=True)
    subject = Column(String(255), nullable=True)
    sent_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class DataSetupStep(Base):
    """A first-day setup step a manager marked done (or started without, like history)."""

    __tablename__ = "data_setup_steps"
    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "step", name="uq_data_setup_steps_step"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = _company()
    mine_id = _mine()
    step = Column(String(30), nullable=False)            # master_data | owners | history | alerts | first_week
    done_by_name = Column(String(255), nullable=True)
    done_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
