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
)

from app.core.database import Base


class BranchBankAccount(Base):
    __tablename__ = "branch_bank_accounts"
    __table_args__ = (
        UniqueConstraint(
            "branch_office_id",
            name="uq_branch_bank_accounts_branch_office_id",
        ),
        CheckConstraint("balance >= 0", name="ck_branch_bank_accounts_balance"),
    )

    id = Column(Integer, primary_key=True)
    branch_office_id = Column(Integer, ForeignKey("offices.id"), nullable=False)
    balance = Column(Numeric(14, 2), nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BranchBankCredit(Base):
    __tablename__ = "branch_bank_credits"
    __table_args__ = (
        CheckConstraint(
            "amount >= 0",
            name="ck_branch_bank_credits_amount",
        ),
        CheckConstraint(
            "balance_after >= 0",
            name="ck_branch_bank_credits_balance_after",
        ),
        Index(
            "ix_branch_bank_credits_account_created",
            "branch_bank_account_id",
            "created_at",
        ),
    )

    id = Column(Integer, primary_key=True)
    branch_bank_account_id = Column(
        Integer,
        ForeignKey("branch_bank_accounts.id"),
        nullable=False,
    )
    amount = Column(Numeric(14, 2), nullable=False)
    balance_after = Column(Numeric(14, 2), nullable=False)
    credited_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BranchBankTransaction(Base):
    __tablename__ = "branch_bank_transactions"
    __table_args__ = (
        CheckConstraint(
            "direction IN ('credit', 'debit')",
            name="ck_branch_bank_transactions_direction",
        ),
        CheckConstraint(
            "amount >= 0",
            name="ck_branch_bank_transactions_amount",
        ),
        CheckConstraint(
            "balance_after >= 0",
            name="ck_branch_bank_transactions_balance_after",
        ),
        UniqueConstraint(
            "source_type",
            "source_id",
            name="uq_branch_bank_transactions_source",
        ),
        Index(
            "ix_branch_bank_transactions_account_date",
            "branch_bank_account_id",
            "business_date",
            "created_at",
        ),
    )

    id = Column(Integer, primary_key=True)
    branch_bank_account_id = Column(
        Integer,
        ForeignKey("branch_bank_accounts.id"),
        nullable=False,
    )
    cash_day_id = Column(Integer, ForeignKey("branch_cash_days.id"), nullable=True)
    source_type = Column(String(40), nullable=False)
    source_id = Column(Integer, nullable=False)
    transaction_type = Column(String(40), nullable=False)
    direction = Column(String(10), nullable=False)
    amount = Column(Numeric(14, 2), nullable=False)
    balance_after = Column(Numeric(14, 2), nullable=False)
    business_date = Column(Date, nullable=False)
    actor_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BranchBankOutflow(Base):
    __tablename__ = "branch_bank_outflows"
    __table_args__ = (
        CheckConstraint(
            "transaction_type IN ('head_office_transfer', 'staff_salary', "
            "'other_expense')",
            name="ck_branch_bank_outflows_type",
        ),
        CheckConstraint("amount > 0", name="ck_branch_bank_outflows_amount"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_branch_bank_outflows_status",
        ),
        CheckConstraint(
            "transaction_type != 'head_office_transfer' OR "
            "destination_account_number IS NOT NULL",
            name="ck_branch_bank_outflows_head_office_account",
        ),
        Index(
            "ix_branch_bank_outflows_branch_date",
            "branch_office_id",
            "business_date",
            "submitted_at",
        ),
        UniqueConstraint(
            "bank_transaction_id",
            name="uq_branch_bank_outflows_bank_transaction",
        ),
    )

    id = Column(Integer, primary_key=True)
    branch_office_id = Column(Integer, ForeignKey("offices.id"), nullable=False)
    bank_transaction_id = Column(
        Integer,
        ForeignKey("branch_bank_transactions.id"),
        nullable=True,
    )
    transaction_type = Column(String(40), nullable=False)
    amount = Column(Numeric(14, 2), nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    payment_proof_key = Column(String(300), nullable=True)
    destination_account_number = Column(String(80), nullable=True)
    utr_number = Column(String(120), nullable=True)
    payee_name = Column(String(150), nullable=True)
    description = Column(Text, nullable=True)
    business_date = Column(Date, nullable=False)
    submitted_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    submitted_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    review_note = Column(Text, nullable=True)


class BranchCashDayAdditionalOpening(Base):
    __tablename__ = "branch_cash_day_additional_openings"
    __table_args__ = (
        CheckConstraint(
            "amount > 0",
            name="ck_branch_cash_day_additional_openings_amount",
        ),
        CheckConstraint(
            "status IN ('awaiting_cashier', 'accepted', 'rejected')",
            name="ck_branch_cash_day_additional_openings_status",
        ),
        Index(
            "ix_branch_cash_day_additional_openings_day_status",
            "cash_day_id",
            "status",
            "id",
        ),
    )

    id = Column(Integer, primary_key=True)
    cash_day_id = Column(Integer, ForeignKey("branch_cash_days.id"), nullable=False)
    amount = Column(Numeric(14, 2), nullable=False)
    status = Column(String(30), nullable=False, default="awaiting_cashier")
    submitted_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    submitted_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    note = Column(Text, nullable=True)
    review_note = Column(Text, nullable=True)
