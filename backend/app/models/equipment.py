from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from app.database import Base


EQUIPMENT_CLASSES = (
    "haul_truck",
    "excavator",
    "loader",
    "dozer",
    "light_vehicle",
    "other",
)

USAGE_METERS = ("hours", "km")

# Mine Dispatch role (separate from the class: a loader can be
# "support" rather than a loading unit). Null = not used by Dispatch.
DISPATCH_ROLES = ("haul", "load", "support")


class Equipment(Base):
    """
    Shared equipment registry: one row per machine.

    Fuel uses it first; Mine Dispatch and Maintenance reuse the
    same rows so a machine is set up once per site.

    Tenant boundary:
        company_id + mine_id
    """

    __tablename__ = "equipment"

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "mine_id",
            "code",
            name="uq_equipment_tenant_code",
        ),
        Index(
            "ix_equipment_tenant",
            "company_id",
            "mine_id",
        ),
        CheckConstraint(
            "dispatch_role IS NULL OR dispatch_role IN ('haul', 'load', 'support')",
            name="ck_equipment_dispatch_role",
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

    # Site identifier painted on the machine, e.g. MT86-04.
    code = Column(String(50), nullable=False)

    model = Column(String(120), nullable=True)

    equipment_class = Column(String(30), nullable=False, default="other")

    # Capacity of the machine's own fuel tank, in litres.
    fuel_tank_l = Column(Numeric(10, 1), nullable=True)

    # hours (hour meter) or km (odometer)
    usage_meter = Column(String(10), nullable=False, default="hours")

    # Expected litres per hour (or per 100 km for odometer units).
    baseline_lph = Column(Numeric(8, 2), nullable=True)

    # manufacturer | history | manual
    baseline_source = Column(String(20), nullable=True)

    # Identifier in an external telematics system (Wialon,
    # VisionLink, ...). Not used until telematics is connected.
    telematics_ref = Column(String(120), nullable=True)

    # --- Mine Dispatch fields (shared registry, Dispatch plan T2) ---

    # haul | load | support, or null when Dispatch does not use it.
    dispatch_role = Column(String(20), nullable=True)

    # Rated payload in tonnes. Checks load factors and plan capacity;
    # never used as a tonnage fallback (missing is not zero).
    nominal_payload_t = Column(Numeric(8, 1), nullable=True)

    # The driver uses the Dispatch driver phone (board M4).
    has_driver_phone = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    is_active = Column(Boolean, nullable=False, default=True)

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
