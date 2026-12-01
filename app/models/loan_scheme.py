from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)

from app.core.database import Base


class LoanScheme(Base):
    __tablename__ = "loan_schemes"
    __table_args__ = (
        CheckConstraint("min_amount > 0", name="ck_loan_schemes_min_amount_positive"),
        CheckConstraint("max_amount >= min_amount", name="ck_loan_schemes_amount_range"),
        CheckConstraint(
            "annual_interest_rate >= 0 AND annual_interest_rate <= 100",
            name="ck_loan_schemes_interest_rate_range",
        ),
        CheckConstraint(
            "interest_method IN ('flat', 'reducing_balance')",
            name="ck_loan_schemes_interest_method",
        ),
        CheckConstraint(
            "repayment_frequency IN ('daily', 'weekly', 'monthly')",
            name="ck_loan_schemes_repayment_frequency",
        ),
        CheckConstraint(
            "processing_fee_type IN ('none', 'fixed', 'percentage')",
            name="ck_loan_schemes_processing_fee_type",
        ),
        CheckConstraint(
            "min_tenure_months >= 1 AND max_tenure_months >= min_tenure_months",
            name="ck_loan_schemes_tenure_range",
        ),
        CheckConstraint(
            "processing_fee_value >= 0",
            name="ck_loan_schemes_processing_fee_nonnegative",
        ),
        CheckConstraint(
            "processing_fee_type != 'none' OR processing_fee_value = 0",
            name="ck_loan_schemes_no_fee_value",
        ),
        CheckConstraint(
            "processing_fee_type != 'percentage' OR processing_fee_value <= 100",
            name="ck_loan_schemes_percentage_fee_range",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_loan_schemes_status",
        ),
        UniqueConstraint("code", name="uq_loan_schemes_code"),
    )

    id = Column(Integer, primary_key=True)
    code = Column(String(20), nullable=False)
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    min_amount = Column(Numeric(14, 2), nullable=False)
    max_amount = Column(Numeric(14, 2), nullable=False)
    annual_interest_rate = Column(Numeric(6, 3), nullable=False)
    interest_method = Column(String(30), nullable=False)
    min_tenure_months = Column(Integer, nullable=False)
    max_tenure_months = Column(Integer, nullable=False)
    repayment_frequency = Column(String(20), nullable=False)
    processing_fee_type = Column(String(20), nullable=False)
    processing_fee_value = Column(Numeric(12, 2), nullable=False, default=0)
    guarantor_required = Column(Boolean, nullable=False, default=False)
    collateral_required = Column(Boolean, nullable=False, default=False)
    status = Column(String(20), nullable=False, default="inactive")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
