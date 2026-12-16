from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    UniqueConstraint,
)

from app.core.database import Base


class BranchSavingsWithdrawalLimit(Base):
    __tablename__ = "branch_savings_withdrawal_limits"
    __table_args__ = (
        UniqueConstraint(
            "branch_office_id",
            name="uq_branch_savings_withdrawal_limits_branch",
        ),
        CheckConstraint(
            "daily_limit > 0",
            name="ck_branch_savings_withdrawal_limits_positive",
        ),
    )

    id = Column(Integer, primary_key=True)
    branch_office_id = Column(Integer, ForeignKey("offices.id"), nullable=False)
    daily_limit = Column(Numeric(14, 2), nullable=False)
    updated_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
