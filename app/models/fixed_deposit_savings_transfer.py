from datetime import datetime

from sqlalchemy import (
    Column,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)

from app.core.database import Base


class FixedDepositSavingsTransfer(Base):
    __tablename__ = "fixed_deposit_savings_transfers"
    __table_args__ = (
        UniqueConstraint(
            "application_id",
            name="uq_fixed_deposit_savings_transfers_application",
        ),
        CheckConstraint(
            "amount > 0",
            name="ck_fixed_deposit_savings_transfer_amount",
        ),
        CheckConstraint(
            "savings_balance_after >= 0",
            name="ck_fixed_deposit_savings_transfer_balance",
        ),
    )

    id = Column(Integer, primary_key=True)
    application_id = Column(
        Integer,
        ForeignKey("fixed_deposit_account_applications.id"),
        nullable=False,
    )
    savings_account_id = Column(
        Integer,
        ForeignKey("savings_accounts.id"),
        nullable=False,
    )
    fixed_deposit_account_id = Column(
        Integer,
        ForeignKey("fixed_deposit_accounts.id"),
        nullable=False,
    )
    member_application_id = Column(
        Integer,
        ForeignKey("member_applications.id"),
        nullable=False,
    )
    branch_office_id = Column(Integer, ForeignKey("offices.id"), nullable=False)
    amount = Column(Numeric(14, 2), nullable=False)
    savings_balance_after = Column(Numeric(14, 2), nullable=False)
    approved_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    business_date = Column(Date, nullable=False)
    occurred_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        server_default=func.now(),
    )
    transfer_code = Column(String(40), nullable=False, unique=True)
