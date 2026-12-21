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
    UniqueConstraint,
    false,
    func,
)

from app.core.database import Base


class FixedDepositAccount(Base):
    __tablename__ = "fixed_deposit_accounts"
    __table_args__ = (
        UniqueConstraint(
            "account_number",
            name="uq_fixed_deposit_accounts_account_number",
        ),
        UniqueConstraint(
            "application_id",
            name="uq_fixed_deposit_accounts_application_id",
        ),
        CheckConstraint(
            "principal_amount > 0",
            name="ck_fixed_deposit_accounts_principal_positive",
        ),
    )

    id = Column(Integer, primary_key=True)
    account_number = Column(String(16), nullable=False)
    application_id = Column(
        Integer,
        ForeignKey("fixed_deposit_account_applications.id"),
        nullable=False,
    )
    member_application_id = Column(
        Integer,
        ForeignKey("member_applications.id"),
        nullable=False,
    )
    scheme_id = Column(Integer, ForeignKey("deposit_schemes.id"), nullable=False)
    branch_office_id = Column(Integer, ForeignKey("offices.id"), nullable=False)
    principal_amount = Column(Numeric(14, 2), nullable=False)
    auto_renewal_requested = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    opened_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    opened_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        server_default=func.now(),
    )
