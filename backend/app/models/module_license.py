from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from app.database import Base


class MineModule(Base):
    """
    A product module licensed to one mine (site).

    Core Intelligence is implicit for every existing customer, so
    no row is needed for it. Every other module (fuel, dispatch,
    ...) is off until a row with status "active" exists.

    Tenant boundary:
        company_id + mine_id
    """

    __tablename__ = "mine_modules"

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "mine_id",
            "module_key",
            name="uq_mine_modules_tenant_module",
        ),
        Index(
            "ix_mine_modules_tenant",
            "company_id",
            "mine_id",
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

    # fuel, dispatch, data_management, ...
    module_key = Column(String(50), nullable=False)

    # active | suspended
    status = Column(String(20), nullable=False, default="active")

    activated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    notes = Column(String(500), nullable=True)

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
