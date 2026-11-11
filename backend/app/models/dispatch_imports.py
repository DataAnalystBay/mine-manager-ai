"""
Mine Dispatch data model, Phase D3: Excel imports (migration DM3a).
Tech plan section 2.4: the same shape as Fuel's import tables.

An import is kept whole and undone whole. Undone trips and delays are
voided with a revision, never deleted; an undone plan import puts the
draft back the way it was.
"""

from sqlalchemy import JSON, Column, DateTime, Index, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from app.database import Base
from app.models.dispatch import _Tenant


IMPORT_DATASETS = ("plan", "trips", "delays")

IMPORT_STATUSES = ("draft", "imported", "undone")

ALIAS_KINDS = ("equipment", "point", "material", "reason")


class DispatchImportBatch(_Tenant, Base):
    """One Excel/CSV import of a shift plan, trips or delays."""

    __tablename__ = "dispatch_import_batches"

    __table_args__ = (
        Index("ix_dispatch_import_batches_tenant", "company_id", "mine_id"),
    )

    id = Column(Integer, primary_key=True, index=True)

    # plan | trips | delays
    dataset = Column(String(20), nullable=False)
    filename = Column(String(255), nullable=False)

    # draft | imported | undone
    status = Column(String(20), nullable=False, default="draft")

    columns = Column(JSON, nullable=False)
    rows = Column(JSON, nullable=False)
    mapping = Column(JSON, nullable=True)
    options = Column(JSON, nullable=True)
    summary = Column(JSON, nullable=True)

    # What the import wrote, for undo: trip ids, delay ids, or the plan
    # and the draft lines it replaced.
    records = Column(JSON, nullable=True)

    created_by_user_id = Column(Integer, nullable=True)
    created_by_name = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    imported_at = Column(DateTime(timezone=True), nullable=True)
    undone_at = Column(DateTime(timezone=True), nullable=True)
    undone_by_name = Column(String(255), nullable=True)


class DispatchImportAlias(_Tenant, Base):
    """A remembered match: a name used in the mine's file -> our ID."""

    __tablename__ = "dispatch_import_aliases"

    __table_args__ = (
        UniqueConstraint("company_id", "mine_id", "kind", "raw_value", name="uq_dispatch_import_aliases_tenant_value"),
    )

    id = Column(Integer, primary_key=True, index=True)

    # equipment | point | material | reason
    kind = Column(String(20), nullable=False)
    raw_value = Column(String(120), nullable=False)
    target_id = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
