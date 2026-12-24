
from datetime import datetime
from decimal import Decimal
from secrets import token_hex

from sqlalchemy import (
    Column,
    Integer,
    String,
    Date,
    DateTime,
    Numeric,
    Text,
    ForeignKey,
    CheckConstraint,
    Index,
)

from app.core.database import Base


class AgricultureCultivation(Base):
    __tablename__ = "agriculture_cultivations"

    __table_args__ = (
        CheckConstraint(
            "cultivated_area > 0",
            name="ck_agri_cultivation_area_positive",
        ),
        CheckConstraint(
            "expected_yield IS NULL OR expected_yield >= 0",
            name="ck_agri_expected_yield_positive",
        ),
        CheckConstraint(
            "actual_yield IS NULL OR actual_yield >= 0",
            name="ck_agri_actual_yield_positive",
        ),
        Index("ix_agri_cultivation_farmer_id", "farmer_id"),
        Index("ix_agri_cultivation_land_id", "land_id"),
        Index("ix_agri_cultivation_crop_id", "crop_id"),
        Index("ix_agri_cultivation_status", "status"),
        Index("ix_agri_cultivation_start_date", "start_date"),
    )

    id = Column(Integer, primary_key=True, index=True)

    cultivation_code = Column(
        String(40),
        unique=True,
        nullable=False,
        index=True,
        default=lambda: f"CUL-{token_hex(6).upper()}",
    )

    # Farmer reference
    farmer_id = Column(
        Integer,
        ForeignKey("agriculture_farmers.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # Registered land reference
    land_id = Column(
        Integer,
        ForeignKey("agriculture_land_details.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # Crop master reference
    crop_id = Column(
        Integer,
        ForeignKey("agriculture_crops.id", ondelete="RESTRICT"),
        nullable=False,
    )

    season = Column(
        String(30),
        nullable=False,
    )

    financial_year = Column(
        String(20),
        nullable=True,
    )

    start_date = Column(
        Date,
        nullable=False,
    )

    expected_harvest_date = Column(
        Date,
        nullable=True,
    )

    actual_harvest_date = Column(
        Date,
        nullable=True,
    )

    cultivated_area = Column(
        Numeric(12, 3),
        nullable=False,
    )

    area_unit = Column(
        String(20),
        nullable=False,
        default="ACRE",
    )

    expected_yield = Column(
        Numeric(14, 3),
        nullable=True,
    )

    actual_yield = Column(
        Numeric(14, 3),
        nullable=True,
    )

    yield_unit = Column(
        String(30),
        nullable=False,
        default="KG",
    )

    status = Column(
        String(20),
        nullable=False,
        default="DRAFT",
    )

    remarks = Column(
        Text,
        nullable=True,
    )

    rejection_reason = Column(
        Text,
        nullable=True,
    )

    created_by = Column(
        Integer,
        nullable=True,
    )

    updated_by = Column(
        Integer,
        nullable=True,
    )

    approved_by = Column(
        Integer,
        nullable=True,
    )

    approved_at = Column(
        DateTime,
        nullable=True,
    )

    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )

    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )
