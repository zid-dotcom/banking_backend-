
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Numeric,
    DateTime,
    Boolean,
    ForeignKey,
    CheckConstraint,
    UniqueConstraint,
    Index,
)

from app.core.database import Base


class AgricultureLoanScheme(Base):
    __tablename__ = "agriculture_loan_schemes"

    __table_args__ = (
        UniqueConstraint(
            "scheme_code",
            name="uq_agriculture_loan_schemes_scheme_code",
        ),
        CheckConstraint(
            "min_loan_amount > 0",
            name="ck_agri_loan_scheme_min_amount_positive",
        ),
        CheckConstraint(
            "max_loan_amount >= min_loan_amount",
            name="ck_agri_loan_scheme_max_amount",
        ),
        CheckConstraint(
            "interest_rate >= 0 AND interest_rate <= 100",
            name="ck_agri_loan_scheme_interest_rate",
        ),
        CheckConstraint(
            "tenure_months > 0",
            name="ck_agri_loan_scheme_tenure",
        ),
        CheckConstraint(
            "processing_fee >= 0",
            name="ck_agri_loan_scheme_processing_fee",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE')",
            name="ck_agri_loan_scheme_status",
        ),
        CheckConstraint(
            "interest_type IN ('FLAT', 'REDUCING')",
            name="ck_agri_loan_scheme_interest_type",
        ),
        CheckConstraint(
            "repayment_frequency IN ('MONTHLY', 'QUARTERLY', 'HALF_YEARLY', 'YEARLY', 'AT_MATURITY')",
            name="ck_agri_loan_scheme_repayment_frequency",
        ),
        Index("ix_agri_loan_scheme_status", "status"),
        Index("ix_agri_loan_scheme_name", "scheme_name"),
    )

    id = Column(Integer, primary_key=True, index=True)

    scheme_code = Column(
        String(30),
        nullable=False,
    )

    scheme_name = Column(
        String(150),
        nullable=False,
    )

    description = Column(
        Text,
        nullable=True,
    )

    min_loan_amount = Column(
        Numeric(14, 2),
        nullable=False,
    )

    max_loan_amount = Column(
        Numeric(14, 2),
        nullable=False,
    )

    interest_rate = Column(
        Numeric(5, 2),
        nullable=False,
    )

    interest_type = Column(
        String(20),
        nullable=False,
        default="REDUCING",
    )

    tenure_months = Column(
        Integer,
        nullable=False,
    )

    repayment_frequency = Column(
        String(20),
        nullable=False,
        default="MONTHLY",
    )

    processing_fee = Column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
    )

    requires_land_details = Column(
        Boolean,
        nullable=False,
        default=True,
    )

    requires_cultivation_details = Column(
        Boolean,
        nullable=False,
        default=True,
    )

    requires_guarantor = Column(
        Boolean,
        nullable=False,
        default=False,
    )

    requires_security = Column(
        Boolean,
        nullable=False,
        default=False,
    )

    security_description = Column(
        Text,
        nullable=True,
    )

    eligibility_criteria = Column(
        Text,
        nullable=True,
    )

    required_documents = Column(
        Text,
        nullable=True,
    )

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
