from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)

from app.core.database import Base


class SavingsAccountApplication(Base):
    __tablename__ = "savings_account_applications"
    __table_args__ = (
        UniqueConstraint("application_code", name="uq_savings_account_applications_code"),
        CheckConstraint(
            "application_status IN ('pending', 'approved', 'rejected')",
            name="ck_savings_account_applications_status",
        ),
        CheckConstraint(
            "deposit_amount > 0",
            name="ck_savings_account_applications_deposit_amount",
        ),
        CheckConstraint(
            "payment_method IS NULL OR payment_method IN ('online', 'cash')",
            name="ck_savings_account_applications_payment_method",
        ),
    )

    id = Column(Integer, primary_key=True)
    application_code = Column(String(40), nullable=False)
    member_application_id = Column(
        Integer,
        ForeignKey("member_applications.id"),
        nullable=False,
    )
    scheme_id = Column(Integer, ForeignKey("savings_schemes.id"), nullable=False)
    deposit_amount = Column(Numeric(14, 2), nullable=False)
    nominee_name = Column(String(150), nullable=False)
    nominee_relationship = Column(String(60), nullable=False)
    nominee_date_of_birth = Column(Date, nullable=False)
    nominee_aadhaar_encrypted = Column(Text, nullable=True)
    nominee_aadhaar_last4 = Column(String(4), nullable=True)
    payment_method = Column(String(20), nullable=True)
    payment_transaction_id = Column(String(120), nullable=True)
    payment_proof_key = Column(String(300), nullable=True)
    branch_office_id = Column(Integer, ForeignKey("offices.id"), nullable=False)
    submitted_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    application_status = Column(String(20), nullable=False, default="pending")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class FixedDepositAccountApplication(Base):
    __tablename__ = "fixed_deposit_account_applications"
    __table_args__ = (
        UniqueConstraint("application_code", name="uq_fixed_deposit_account_applications_code"),
        CheckConstraint(
            "application_status IN ('pending', 'approved', 'rejected')",
            name="ck_fixed_deposit_account_applications_status",
        ),
        CheckConstraint(
            "deposit_amount > 0",
            name="ck_fixed_deposit_account_applications_deposit_amount",
        ),
        CheckConstraint(
            "payment_method IS NULL OR payment_method IN "
            "('online', 'cash', 'savings_transfer', 'cheque')",
            name="ck_fixed_deposit_account_applications_payment_method",
        ),
        CheckConstraint(
            "(payment_method = 'savings_transfer' "
            "AND source_savings_account_id IS NOT NULL) OR "
            "(payment_method != 'savings_transfer' "
            "AND source_savings_account_id IS NULL) OR "
            "(payment_method IS NULL AND source_savings_account_id IS NULL)",
            name="ck_fixed_deposit_account_applications_savings_source",
        ),
    )

    id = Column(Integer, primary_key=True)
    application_code = Column(String(40), nullable=False)
    member_application_id = Column(
        Integer,
        ForeignKey("member_applications.id"),
        nullable=False,
    )
    scheme_id = Column(Integer, ForeignKey("deposit_schemes.id"), nullable=False)
    deposit_amount = Column(Numeric(14, 2), nullable=False)
    nominee_name = Column(String(150), nullable=True)
    nominee_relationship = Column(String(60), nullable=True)
    nominee_date_of_birth = Column(Date, nullable=True)
    nominee_aadhaar_encrypted = Column(Text, nullable=True)
    nominee_aadhaar_last4 = Column(String(4), nullable=True)
    nominee_aadhaar_front_key = Column(String(300), nullable=True)
    nominee_aadhaar_back_key = Column(String(300), nullable=True)
    nominee_pan_encrypted = Column(Text, nullable=True)
    nominee_pan_last4 = Column(String(4), nullable=True)
    payment_method = Column(String(20), nullable=True)
    source_savings_account_id = Column(
        Integer,
        ForeignKey("savings_accounts.id"),
        nullable=True,
    )
    payment_transaction_id = Column(String(120), nullable=True)
    payment_proof_key = Column(String(300), nullable=True)
    auto_renewal_requested = Column(Boolean, nullable=False, default=False)
    branch_office_id = Column(Integer, ForeignKey("offices.id"), nullable=False)
    submitted_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    application_status = Column(String(20), nullable=False, default="pending")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
