from datetime import datetime

from sqlalchemy import (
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


class SavingsScheme(Base):
    __tablename__ = "savings_schemes"
    __table_args__ = (
        UniqueConstraint("code", name="uq_savings_schemes_code"),
        CheckConstraint(
            "min_opening_balance >= 0",
            name="ck_savings_schemes_min_opening_balance",
        ),
        CheckConstraint(
            "minimum_maintained_balance >= 0",
            name="ck_savings_schemes_minimum_maintained_balance",
        ),
        CheckConstraint(
            "min_opening_balance >= minimum_maintained_balance",
            name="ck_savings_schemes_opening_balance",
        ),
        CheckConstraint(
            "annual_interest_rate >= 0 AND annual_interest_rate <= 100",
            name="ck_savings_schemes_interest_rate",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_savings_schemes_status",
        ),
    )

    id = Column(Integer, primary_key=True)
    code = Column(String(20), nullable=False)
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    min_opening_balance = Column(Numeric(14, 2), nullable=False)
    minimum_maintained_balance = Column(Numeric(14, 2), nullable=False)
    annual_interest_rate = Column(Numeric(6, 3), nullable=False)
    status = Column(String(20), nullable=False, default="inactive")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
