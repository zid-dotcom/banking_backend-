
from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    Numeric,
    Date,
    DateTime,
    Boolean,
    ForeignKey,
    Text,
    UniqueConstraint,
    CheckConstraint,
    Index,
)

from app.core.database import Base


class AgricultureLandDetail(Base):
    __tablename__ = "agriculture_land_details"

    __table_args__ = (
        UniqueConstraint(
            "farmer_id",
            "survey_number",
            "sub_division_number",
            name="uq_agriculture_land_survey",
        ),
        CheckConstraint(
            "ownership_type IN ('OWNED', 'LEASED')",
            name="ck_agriculture_land_ownership",
        ),
        CheckConstraint(
            "total_area > 0",
            name="ck_agriculture_land_total_area",
        ),
        CheckConstraint(
            "cultivable_area >= 0 AND cultivable_area <= total_area",
            name="ck_agriculture_land_cultivable_area",
        ),
        Index("ix_agriculture_land_farmer", "farmer_id"),
        Index("ix_agriculture_land_branch", "branch_office_id"),
    )

    id = Column(Integer, primary_key=True, index=True)

    farmer_id = Column(
        Integer,
        ForeignKey("agriculture_farmers.id", ondelete="RESTRICT"),
        nullable=False,
    )

    branch_office_id = Column(
        Integer,
        ForeignKey("offices.id"),
        nullable=False,
    )

    survey_number = Column(String(50), nullable=False)

    sub_division_number = Column(
        String(50),
        nullable=False,
        default="0",
    )

    village = Column(String(150), nullable=False)
    taluk = Column(String(150), nullable=False)
    district = Column(String(150), nullable=False)
    panchayat = Column(String(150), nullable=True)
    state = Column(String(150), nullable=False, default="Kerala")
    pincode = Column(String(10), nullable=True)

    ownership_type = Column(
        String(20),
        nullable=False,
    )

    owner_name = Column(String(150), nullable=True)

    lease_start_date = Column(Date, nullable=True)
    lease_end_date = Column(Date, nullable=True)

    total_area = Column(
        Numeric(12, 4),
        nullable=False,
    )

    cultivable_area = Column(
        Numeric(12, 4),
        nullable=False,
    )

    area_unit = Column(
        String(20),
        nullable=False,
        default="ACRE",
    )

    land_type = Column(String(50), nullable=True)

    soil_type = Column(String(100), nullable=True)

    irrigation_type = Column(String(100), nullable=True)

    water_source = Column(String(100), nullable=True)

    has_electricity = Column(
        Boolean,
        nullable=False,
        default=False,
    )

    land_document_key = Column(String(500), nullable=True)

    verification_status = Column(
        String(30),
        nullable=False,
        default="PENDING",
    )

    verified_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )

    verified_at = Column(DateTime, nullable=True)

    verification_remarks = Column(Text, nullable=True)

    remarks = Column(Text, nullable=True)

    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
    )

    created_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )

    updated_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
