from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)

from app.core.database import Base


class BranchCashDay(Base):
    __tablename__ = "branch_cash_days"
    __table_args__ = (
        UniqueConstraint(
            "branch_office_id",
            "business_date",
            name="uq_branch_cash_days_branch_date",
        ),
        CheckConstraint(
            "status IN ('holiday', 'awaiting_cashier', 'open', "
            "'awaiting_accountant', 'approved')",
            name="ck_branch_cash_days_status",
        ),
        CheckConstraint(
            "opening_amount IS NULL OR opening_amount >= 0",
            name="ck_branch_cash_days_opening_amount",
        ),
        CheckConstraint(
            "closing_amount IS NULL OR closing_amount >= 0",
            name="ck_branch_cash_days_closing_amount",
        ),
        Index(
            "ix_branch_cash_days_branch_status_date",
            "branch_office_id",
            "status",
            "business_date",
        ),
    )

    id = Column(Integer, primary_key=True)
    branch_office_id = Column(Integer, ForeignKey("offices.id"), nullable=False)
    business_date = Column(Date, nullable=False)
    status = Column(String(30), nullable=False)
    opening_amount = Column(Numeric(14, 2), nullable=True)
    opening_submitted_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    opening_submitted_at = Column(DateTime, nullable=True)
    opening_accepted_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    opening_accepted_at = Column(DateTime, nullable=True)
    closing_amount = Column(Numeric(14, 2), nullable=True)
    closing_submitted_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    closing_submitted_at = Column(DateTime, nullable=True)
    closing_approved_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    closing_approved_at = Column(DateTime, nullable=True)
    holiday_reason = Column(Text, nullable=True)
    holiday_marked_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    holiday_marked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BranchCashTransaction(Base):
    __tablename__ = "branch_cash_transactions"
    __table_args__ = (
        UniqueConstraint("transaction_code", name="uq_branch_cash_transactions_code"),
        CheckConstraint(
            "transaction_type IN ('deposit', 'withdrawal', 'investment_payment', "
            "'investment_enrollment_payment', "
            "'member_registration_payment', 'share_purchase_payment', "
            "'savings_opening_payment', 'fixed_deposit_payment')",
            name="ck_branch_cash_transactions_type",
        ),
        CheckConstraint(
            "(transaction_type IN ('investment_payment', "
            "'investment_enrollment_payment') "
            "AND investment_enrollment_id IS NOT NULL "
            "AND savings_account_id IS NULL "
            "AND member_application_id IS NULL AND share_id IS NULL "
            "AND savings_application_id IS NULL "
            "AND fixed_deposit_application_id IS NULL) OR "
            "(transaction_type IN ('deposit', 'withdrawal') "
            "AND savings_account_id IS NOT NULL "
            "AND investment_enrollment_id IS NULL "
            "AND member_application_id IS NULL AND share_id IS NULL "
            "AND savings_application_id IS NULL "
            "AND fixed_deposit_application_id IS NULL) OR "
            "(transaction_type = 'member_registration_payment' "
            "AND member_application_id IS NOT NULL "
            "AND investment_enrollment_id IS NULL AND savings_account_id IS NULL "
            "AND share_id IS NULL AND savings_application_id IS NULL "
            "AND fixed_deposit_application_id IS NULL) OR "
            "(transaction_type = 'share_purchase_payment' "
            "AND share_id IS NOT NULL "
            "AND investment_enrollment_id IS NULL AND savings_account_id IS NULL "
            "AND member_application_id IS NULL AND savings_application_id IS NULL "
            "AND fixed_deposit_application_id IS NULL) OR "
            "(transaction_type = 'savings_opening_payment' "
            "AND savings_application_id IS NOT NULL "
            "AND investment_enrollment_id IS NULL AND savings_account_id IS NULL "
            "AND member_application_id IS NULL AND share_id IS NULL "
            "AND fixed_deposit_application_id IS NULL) OR "
            "(transaction_type = 'fixed_deposit_payment' "
            "AND fixed_deposit_application_id IS NOT NULL "
            "AND investment_enrollment_id IS NULL AND savings_account_id IS NULL "
            "AND member_application_id IS NULL AND share_id IS NULL "
            "AND savings_application_id IS NULL)",
            name="ck_branch_cash_transactions_target",
        ),
        CheckConstraint(
            "source_type IN ('cashier', 'collection_agent')",
            name="ck_branch_cash_transactions_source",
        ),
        CheckConstraint(
            "status IN ('pending_cashier', 'verified', 'rejected')",
            name="ck_branch_cash_transactions_status",
        ),
        CheckConstraint("amount > 0", name="ck_branch_cash_transactions_amount"),
        Index(
            "ix_branch_cash_transactions_day_status",
            "cash_day_id",
            "status",
        ),
        Index(
            "uq_branch_cash_transactions_member_application",
            "member_application_id",
            unique=True,
            sqlite_where=text("member_application_id IS NOT NULL"),
            postgresql_where=text("member_application_id IS NOT NULL"),
        ),
        Index(
            "uq_branch_cash_transactions_share",
            "share_id",
            unique=True,
            sqlite_where=text("share_id IS NOT NULL"),
            postgresql_where=text("share_id IS NOT NULL"),
        ),
        Index(
            "uq_branch_cash_transactions_savings_application",
            "savings_application_id",
            unique=True,
            sqlite_where=text("savings_application_id IS NOT NULL"),
            postgresql_where=text("savings_application_id IS NOT NULL"),
        ),
        Index(
            "uq_branch_cash_transactions_fixed_deposit_application",
            "fixed_deposit_application_id",
            unique=True,
            sqlite_where=text("fixed_deposit_application_id IS NOT NULL"),
            postgresql_where=text("fixed_deposit_application_id IS NOT NULL"),
        ),
    )

    id = Column(Integer, primary_key=True)
    transaction_code = Column(String(40), nullable=False)
    cash_day_id = Column(Integer, ForeignKey("branch_cash_days.id"), nullable=False)
    investment_enrollment_id = Column(
        Integer,
        ForeignKey("investment_enrollments.id"),
        nullable=True,
    )
    savings_account_id = Column(
        Integer,
        ForeignKey("savings_accounts.id"),
        nullable=True,
    )
    member_application_id = Column(
        Integer,
        ForeignKey("member_applications.id"),
        nullable=True,
    )
    share_id = Column(Integer, ForeignKey("shares.id"), nullable=True)
    savings_application_id = Column(
        Integer,
        ForeignKey("savings_account_applications.id"),
        nullable=True,
    )
    fixed_deposit_application_id = Column(
        Integer,
        ForeignKey("fixed_deposit_account_applications.id"),
        nullable=True,
    )
    transaction_type = Column(String(40), nullable=False)
    amount = Column(Numeric(14, 2), nullable=False)
    source_type = Column(String(30), nullable=False)
    status = Column(String(30), nullable=False)
    reference = Column(String(120), nullable=True)
    note = Column(Text, nullable=True)
    submitted_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    submitted_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    balance_after = Column(Numeric(14, 2), nullable=True)


class BranchCashDayAudit(Base):
    __tablename__ = "branch_cash_day_audits"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('holiday_marked', 'opening_submitted', "
            "'opening_updated', 'opening_accepted', 'opening_rejected', "
            "'additional_opening_submitted', 'additional_opening_accepted', "
            "'additional_opening_rejected', "
            "'transaction_submitted', 'transaction_verified', "
            "'transaction_rejected', 'closing_submitted', 'closing_returned', "
            "'closing_approved')",
            name="ck_branch_cash_day_audits_event",
        ),
        Index(
            "ix_branch_cash_day_audits_day_id",
            "cash_day_id",
            "id",
        ),
    )

    id = Column(Integer, primary_key=True)
    cash_day_id = Column(Integer, ForeignKey("branch_cash_days.id"), nullable=False)
    transaction_id = Column(
        Integer,
        ForeignKey("branch_cash_transactions.id"),
        nullable=True,
    )
    event_type = Column(String(40), nullable=False)
    actor_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    occurred_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    note = Column(Text, nullable=True)
