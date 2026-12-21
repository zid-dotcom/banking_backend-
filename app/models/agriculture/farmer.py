
from datetime import datetime
from secrets import token_hex

from sqlalchemy import (
    Column,
    Integer,
    String,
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


class AgricultureFarmer(Base):
    __tablename__ = "agriculture_farmers"

    __table_args__ = (
        UniqueConstraint(
            "member_application_id",
            name="uq_agriculture_farmer_member_application",
        ),
        UniqueConstraint(
            "farmer_code",
            name="uq_agriculture_farmer_code",
        ),
        CheckConstraint(
            "farming_type IN ('OWNER', 'TENANT', 'BOTH')",
            name="ck_agriculture_farmer_farming_type",
        ),
        Index("ix_agriculture_farmers_branch", "branch_office_id"),
        Index("ix_agriculture_farmers_status", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)

    farmer_code = Column(
        String(30),
        nullable=False,
        unique=True,
        default=lambda: f"AGR-{token_hex(5).upper()}",
    )

    member_application_id = Column(
        Integer,
        ForeignKey("member_applications.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )

    branch_office_id = Column(
        Integer,
        ForeignKey("offices.id"),
        nullable=False,
    )

    farming_type = Column(
        String(20),
        nullable=False,
        default="OWNER",
    )

    occupation = Column(String(100), nullable=True)

    agricultural_experience_years = Column(
        Integer,
        nullable=True,
    )

    village = Column(String(150), nullable=True)
    panchayat = Column(String(150), nullable=True)
    taluk = Column(String(150), nullable=True)
    district = Column(String(150), nullable=True)
    state = Column(String(150), nullable=True, default="Kerala")
    pincode = Column(String(10), nullable=True)

    alternative_phone = Column(String(20), nullable=True)

    remarks = Column(Text, nullable=True)

    status = Column(
        String(20),
        nullable=False,
        default="ACTIVE",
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
