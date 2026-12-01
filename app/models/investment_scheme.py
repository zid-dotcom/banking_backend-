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


class InvestmentScheme(Base):
    __tablename__ = "investment_schemes"
    __table_args__ = (
        UniqueConstraint("code", name="uq_investment_schemes_code"),
        CheckConstraint("daily_amount > 0", name="ck_investment_schemes_daily_amount"),
        CheckConstraint("weekly_amount > 0", name="ck_investment_schemes_weekly_amount"),
        CheckConstraint("monthly_amount > 0", name="ck_investment_schemes_monthly_amount"),
        CheckConstraint(
            "term_months >= 1 AND term_months <= 600",
            name="ck_investment_schemes_term",
        ),
        CheckConstraint(
            "annual_interest_rate >= 0 AND annual_interest_rate <= 100",
            name="ck_investment_schemes_interest_rate",
        ),
        CheckConstraint(
            "interest_method IN ('simple', 'compound_monthly')",
            name="ck_investment_schemes_interest_method",
        ),
        CheckConstraint(
            "early_withdrawal_penalty_percent >= 0 AND early_withdrawal_penalty_percent <= 100",
            name="ck_investment_schemes_early_penalty",
        ),
        CheckConstraint(
            "early_withdrawal_allowed OR early_withdrawal_penalty_percent = 0",
            name="ck_investment_schemes_no_early_penalty",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_investment_schemes_status",
        ),
    )

    id = Column(Integer, primary_key=True)
    code = Column(String(20), nullable=False)
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    daily_amount = Column(Numeric(14, 2), nullable=False)
    weekly_amount = Column(Numeric(14, 2), nullable=False)
    monthly_amount = Column(Numeric(14, 2), nullable=False)
    term_months = Column(Integer, nullable=False)
    annual_interest_rate = Column(Numeric(6, 3), nullable=False)
    interest_method = Column(String(30), nullable=False)
    early_withdrawal_allowed = Column(Boolean, nullable=False, default=False)
    early_withdrawal_penalty_percent = Column(Numeric(5, 2), nullable=False, default=0)
    status = Column(String(20), nullable=False, default="inactive")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
