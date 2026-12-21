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


class SavingsCashApplicationReview(Base):
    __tablename__ = "savings_cash_application_reviews"
    __table_args__ = (
        Index(
            "ix_savings_cash_application_reviews_application_id",
            "application_id",
            "id",
        ),
        CheckConstraint(
            "stage IN ('cashier', 'accountant', 'manager', "
            "'online_accountant', 'district_forward', 'district_accountant', "
            "'branch_manager_forward')",
            name="ck_savings_cash_reviews_stage",
        ),
        CheckConstraint(
            "decision IN ('received', 'not_received', 'approved', "
            "'not_approved', 'rejected', 'credited', 'not_credited', "
            "'forwarded_to_district', 'forwarded_to_manager')",
            name="ck_savings_cash_reviews_decision",
        ),
    )

    id = Column(Integer, primary_key=True)
    application_id = Column(
        Integer,
        ForeignKey("savings_account_applications.id"),
        nullable=False,
    )
    stage = Column(String(30), nullable=False)
    decision = Column(String(30), nullable=False)
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewed_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    note = Column(Text, nullable=True)


class SavingsAccount(Base):
    __tablename__ = "savings_accounts"
    __table_args__ = (
        UniqueConstraint("account_number", name="uq_savings_accounts_account_number"),
        UniqueConstraint(
            "application_id",
            name="uq_savings_accounts_application_id",
        ),
        CheckConstraint("balance >= 0", name="ck_savings_accounts_balance_nonnegative"),
    )

    id = Column(Integer, primary_key=True)
    account_number = Column(String(16), nullable=False)
    application_id = Column(
        Integer,
        ForeignKey("savings_account_applications.id"),
        nullable=False,
    )
    member_application_id = Column(
        Integer,
        ForeignKey("member_applications.id"),
        nullable=False,
    )
    scheme_id = Column(Integer, ForeignKey("savings_schemes.id"), nullable=False)
    branch_office_id = Column(Integer, ForeignKey("offices.id"), nullable=False)
    balance = Column(Numeric(14, 2), nullable=False)
    opened_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    opened_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class SavingsAccountTransaction(Base):
    __tablename__ = "savings_account_transactions"
    __table_args__ = (
        UniqueConstraint(
            "application_id",
            name="uq_savings_account_transactions_application_id",
        ),
        CheckConstraint(
            "transaction_type = 'opening_deposit'",
            name="ck_savings_account_transactions_type",
        ),
        CheckConstraint("amount > 0", name="ck_savings_account_transactions_amount"),
        CheckConstraint(
            "balance_after >= amount",
            name="ck_savings_account_transactions_balance_after",
        ),
    )

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("savings_accounts.id"), nullable=False)
    application_id = Column(
        Integer,
        ForeignKey("savings_account_applications.id"),
        nullable=False,
    )
    transaction_type = Column(String(30), nullable=False)
    amount = Column(Numeric(14, 2), nullable=False)
    balance_after = Column(Numeric(14, 2), nullable=False)
    cash_received_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    funds_verified_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    recorded_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class AccountNumberCounter(Base):
    __tablename__ = "account_number_counters"
    __table_args__ = (
        UniqueConstraint(
            "product_type",
            "branch_office_id",
            name="uq_account_number_counters_product_branch",
        ),
        CheckConstraint(
            "product_type IN ('savings', 'fixed_deposit', 'recurring_deposit', "
            "'investment')",
            name="ck_account_number_counters_product_type",
        ),
        CheckConstraint(
            "next_serial BETWEEN 1 AND 10000000",
            name="ck_account_number_counters_next_serial",
        ),
    )

    id = Column(Integer, primary_key=True)
    product_type = Column(String(30), nullable=False)
    branch_office_id = Column(Integer, ForeignKey("offices.id"), nullable=False)
    next_serial = Column(Integer, nullable=False, default=1)
