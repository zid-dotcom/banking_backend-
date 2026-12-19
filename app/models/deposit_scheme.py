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


class DepositScheme(Base):
    __tablename__ = "deposit_schemes"
    __table_args__ = (
        UniqueConstraint("code", name="uq_deposit_schemes_code"),
        CheckConstraint("min_amount > 0", name="ck_deposit_schemes_min_amount"),
        CheckConstraint("max_amount >= min_amount", name="ck_deposit_schemes_amount_range"),
        CheckConstraint(
            "term_months >= 1 AND term_months <= 600",
            name="ck_deposit_schemes_term",
        ),
        CheckConstraint(
            "annual_interest_rate >= 0 AND annual_interest_rate <= 100",
            name="ck_deposit_schemes_interest_rate",
        ),
        CheckConstraint(
            "interest_method IN ('simple', 'compound_monthly')",
            name="ck_deposit_schemes_interest_method",
        ),
        CheckConstraint(
            "interest_payout_frequency IN ('monthly', 'quarterly', 'maturity')",
            name="ck_deposit_schemes_interest_payout_frequency",
        ),
        CheckConstraint(
            "early_withdrawal_penalty_percent >= 0 AND early_withdrawal_penalty_percent <= 100",
            name="ck_deposit_schemes_early_penalty",
        ),
        CheckConstraint(
            "early_withdrawal_allowed OR early_withdrawal_penalty_percent = 0",
            name="ck_deposit_schemes_no_early_penalty",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_deposit_schemes_status",
        ),
    )

    id = Column(Integer, primary_key=True)
    code = Column(String(20), nullable=False)
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    min_amount = Column(Numeric(14, 2), nullable=False)
    max_amount = Column(Numeric(14, 2), nullable=False)
    term_months = Column(Integer, nullable=False)
    annual_interest_rate = Column(Numeric(6, 3), nullable=False)
    interest_method = Column(String(30), nullable=False)
    interest_payout_frequency = Column(String(20), nullable=False, default="maturity")
    early_withdrawal_allowed = Column(Boolean, nullable=False, default=False)
    early_withdrawal_penalty_percent = Column(Numeric(5, 2), nullable=False, default=0)
    auto_renewal_allowed = Column(Boolean, nullable=False, default=False)
    loan_against_deposit_allowed = Column(Boolean, nullable=False, default=False)
    nominee_facility = Column(Boolean, nullable=False, default=True)
    status = Column(String(20), nullable=False, default="inactive")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
