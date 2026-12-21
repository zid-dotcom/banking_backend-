from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)

from app.core.database import Base


class InvestmentEnrollment(Base):
    __tablename__ = "investment_enrollments"
    __table_args__ = (
        UniqueConstraint(
            "application_code",
            name="uq_investment_enrollments_application_code",
        ),
        CheckConstraint(
            "payment_frequency IN ('daily', 'weekly', 'monthly')",
            name="ck_investment_enrollments_frequency",
        ),
        CheckConstraint(
            "installment_amount > 0",
            name="ck_investment_enrollments_installment_amount",
        ),
        CheckConstraint(
            "payment_method IN ('cash', 'online')",
            name="ck_investment_enrollments_payment_method",
        ),
        CheckConstraint(
            "application_status IN ('pending', 'approved', 'rejected')",
            name="ck_investment_enrollments_status",
        ),
        Index(
            "ix_investment_enrollments_branch_status",
            "branch_office_id",
            "application_status",
        ),
        UniqueConstraint(
            "payment_transaction_id",
            name="uq_investment_enrollments_payment_transaction_id",
        ),
        UniqueConstraint(
            "account_number",
            name="uq_investment_enrollments_account_number",
        ),
    )

    id = Column(Integer, primary_key=True)
    application_code = Column(String(50), nullable=False)
    account_number = Column(String(16), nullable=True)
    member_application_id = Column(
        Integer,
        ForeignKey("member_applications.id"),
        nullable=False,
    )
    scheme_id = Column(Integer, ForeignKey("investment_schemes.id"), nullable=False)
    payment_frequency = Column(String(10), nullable=False)
    installment_amount = Column(Numeric(14, 2), nullable=False)
    payment_method = Column(String(20), nullable=False, default="cash")
    payment_transaction_id = Column(String(120), nullable=True)
    payment_proof_key = Column(String(500), nullable=True)
    branch_office_id = Column(Integer, ForeignKey("offices.id"), nullable=False)
    submitted_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    application_status = Column(String(20), nullable=False, default="pending")
    rejection_reason = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class InvestmentEnrollmentReview(Base):
    __tablename__ = "investment_enrollment_reviews"
    __table_args__ = (
        CheckConstraint(
            "stage IN ('submission', 'cashier', 'accountant', 'manager', "
            "'online_accountant', 'district_forward', 'district_accountant', "
            "'branch_manager_forward')",
            name="ck_investment_enrollment_reviews_stage",
        ),
        CheckConstraint(
            "decision IN ('received', 'not_received', 'approved', "
            "'not_approved', 'rejected', 'submitted', 'credited', "
            "'not_credited', 'forwarded_to_district', 'forwarded_to_manager')",
            name="ck_investment_enrollment_reviews_decision",
        ),
        Index(
            "ix_investment_enrollment_reviews_enrollment_id",
            "enrollment_id",
            "id",
        ),
    )

    id = Column(Integer, primary_key=True)
    enrollment_id = Column(
        Integer,
        ForeignKey("investment_enrollments.id"),
        nullable=False,
    )
    stage = Column(String(30), nullable=False)
    decision = Column(String(30), nullable=False)
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewed_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    note = Column(Text, nullable=True)


class InvestmentEnrollmentPayment(Base):
    __tablename__ = "investment_enrollment_payments"
    __table_args__ = (
        UniqueConstraint(
            "branch_cash_transaction_id",
            name="uq_investment_enrollment_payments_cash_transaction",
        ),
        Index(
            "ix_investment_enrollment_payments_enrollment",
            "enrollment_id",
            "received_at",
            "id",
        ),
        CheckConstraint(
            "amount > 0",
            name="ck_investment_enrollment_payments_amount",
        ),
    )

    id = Column(Integer, primary_key=True)
    enrollment_id = Column(
        Integer,
        ForeignKey("investment_enrollments.id"),
        nullable=False,
    )
    branch_cash_transaction_id = Column(
        Integer,
        ForeignKey("branch_cash_transactions.id"),
        nullable=False,
    )
    amount = Column(Numeric(14, 2), nullable=False)
    received_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    received_at = Column(DateTime, nullable=False, default=datetime.utcnow)
