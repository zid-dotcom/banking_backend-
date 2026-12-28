
from datetime import datetime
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


class AgricultureHarvest(Base):

    __tablename__ = "agriculture_harvests"

    __table_args__ = (
        CheckConstraint(
            "harvested_quantity > 0",
            name="ck_agri_harvest_quantity_positive",
        ),
        CheckConstraint(
            "marketable_quantity >= 0",
            name="ck_agri_harvest_marketable_nonnegative",
        ),
        CheckConstraint(
            "damaged_quantity >= 0",
            name="ck_agri_harvest_damaged_nonnegative",
        ),
        CheckConstraint(
            "rejected_quantity >= 0",
            name="ck_agri_harvest_rejected_nonnegative",
        ),
        CheckConstraint(
            """
            marketable_quantity + damaged_quantity
            + rejected_quantity <= harvested_quantity
            """,
            name="ck_agri_harvest_quantity_breakdown",
        ),
        CheckConstraint(
            """
            moisture_percentage IS NULL OR
            (moisture_percentage >= 0 AND moisture_percentage <= 100)
            """,
            name="ck_agri_harvest_moisture_range",
        ),
        Index(
            "ix_agri_harvest_cultivation_id",
            "cultivation_id",
        ),
        Index(
            "ix_agri_harvest_date",
            "harvest_date",
        ),
        Index(
            "ix_agri_harvest_status",
            "status",
        ),
        Index(
            "ix_agri_harvest_quality",
            "quality_grade",
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )

    harvest_code = Column(
        String(40),
        unique=True,
        nullable=False,
        index=True,
        default=lambda: f"HAR-{token_hex(6).upper()}",
    )

    cultivation_id = Column(
        Integer,
        ForeignKey(
            "agriculture_cultivations.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    harvest_date = Column(
        Date,
        nullable=False,
    )

    harvested_quantity = Column(
        Numeric(14, 3),
        nullable=False,
    )

    marketable_quantity = Column(
        Numeric(14, 3),
        nullable=False,
        default=0,
    )

    damaged_quantity = Column(
        Numeric(14, 3),
        nullable=False,
        default=0,
    )

    rejected_quantity = Column(
        Numeric(14, 3),
        nullable=False,
        default=0,
    )

    unit = Column(
        String(30),
        nullable=False,
        default="KG",
    )

    quality_grade = Column(
        String(20),
        nullable=False,
        default="OTHER",
    )

    moisture_percentage = Column(
        Numeric(5, 2),
        nullable=True,
    )

    storage_type = Column(
        String(50),
        nullable=True,
    )

    storage_location = Column(
        String(250),
        nullable=True,
    )

    storage_remarks = Column(
        Text,
        nullable=True,
    )

    remarks = Column(
        Text,
        nullable=True,
    )

    status = Column(
        String(20),
        nullable=False,
        default="DRAFT",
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
