"""create cash Savings workflow, accounts, and opening ledger

Revision ID: a94c0d1e6f32
Revises: ce4a92b1d730
Create Date: 2026-12-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a94c0d1e6f32"
down_revision: Union[str, Sequence[str], None] = "ce4a92b1d730"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "account_number_counters",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_type", sa.String(length=30), nullable=False),
        sa.Column("branch_office_id", sa.Integer(), nullable=False),
        sa.Column("next_serial", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["branch_office_id"],
            ["offices.id"],
            name="fk_account_number_counters_branch",
        ),
        sa.UniqueConstraint(
            "product_type",
            "branch_office_id",
            name="uq_account_number_counters_product_branch",
        ),
        sa.CheckConstraint(
            "product_type IN ('savings', 'fixed_deposit', 'recurring_deposit')",
            name="ck_account_number_counters_product_type",
        ),
        sa.CheckConstraint(
            "next_serial BETWEEN 1 AND 10000000",
            name="ck_account_number_counters_next_serial",
        ),
    )
    op.create_table(
        "savings_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_number", sa.String(length=16), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("member_application_id", sa.Integer(), nullable=False),
        sa.Column("scheme_id", sa.Integer(), nullable=False),
        sa.Column("branch_office_id", sa.Integer(), nullable=False),
        sa.Column("balance", sa.Numeric(14, 2), nullable=False),
        sa.Column("opened_by_user_id", sa.Integer(), nullable=False),
        sa.Column("opened_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["savings_account_applications.id"],
            name="fk_savings_accounts_application",
        ),
        sa.ForeignKeyConstraint(
            ["member_application_id"],
            ["member_applications.id"],
            name="fk_savings_accounts_member_application",
        ),
        sa.ForeignKeyConstraint(
            ["scheme_id"],
            ["savings_schemes.id"],
            name="fk_savings_accounts_scheme",
        ),
        sa.ForeignKeyConstraint(
            ["branch_office_id"],
            ["offices.id"],
            name="fk_savings_accounts_branch",
        ),
        sa.ForeignKeyConstraint(
            ["opened_by_user_id"],
            ["users.id"],
            name="fk_savings_accounts_opened_by",
        ),
        sa.UniqueConstraint(
            "account_number",
            name="uq_savings_accounts_account_number",
        ),
        sa.UniqueConstraint(
            "application_id",
            name="uq_savings_accounts_application_id",
        ),
        sa.CheckConstraint(
            "balance >= 0",
            name="ck_savings_accounts_balance_nonnegative",
        ),
    )
    op.create_table(
        "savings_account_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("transaction_type", sa.String(length=30), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("balance_after", sa.Numeric(14, 2), nullable=False),
        sa.Column("cash_received_by_user_id", sa.Integer(), nullable=False),
        sa.Column("recorded_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["savings_accounts.id"],
            name="fk_savings_account_transactions_account",
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["savings_account_applications.id"],
            name="fk_savings_account_transactions_application",
        ),
        sa.ForeignKeyConstraint(
            ["cash_received_by_user_id"],
            ["users.id"],
            name="fk_savings_account_transactions_cash_receiver",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_user_id"],
            ["users.id"],
            name="fk_savings_account_transactions_recorded_by",
        ),
        sa.UniqueConstraint(
            "application_id",
            name="uq_savings_account_transactions_application_id",
        ),
        sa.CheckConstraint(
            "transaction_type = 'opening_deposit'",
            name="ck_savings_account_transactions_type",
        ),
        sa.CheckConstraint(
            "amount > 0",
            name="ck_savings_account_transactions_amount",
        ),
        sa.CheckConstraint(
            "balance_after >= amount",
            name="ck_savings_account_transactions_balance_after",
        ),
    )
    op.create_table(
        "savings_cash_application_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("stage", sa.String(length=20), nullable=False),
        sa.Column("decision", sa.String(length=20), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["savings_account_applications.id"],
            name="fk_savings_cash_reviews_application",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
            name="fk_savings_cash_reviews_reviewer",
        ),
        sa.CheckConstraint(
            "stage IN ('cashier', 'accountant', 'manager')",
            name="ck_savings_cash_reviews_stage",
        ),
        sa.CheckConstraint(
            "decision IN ('received', 'not_received', 'approved', "
            "'not_approved', 'rejected')",
            name="ck_savings_cash_reviews_decision",
        ),
    )
    op.create_index(
        "ix_savings_cash_application_reviews_application_id",
        "savings_cash_application_reviews",
        ["application_id", "id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_savings_cash_application_reviews_application_id",
        table_name="savings_cash_application_reviews",
    )
    op.drop_table("savings_cash_application_reviews")
    op.drop_table("savings_account_transactions")
    op.drop_table("savings_accounts")
    op.drop_table("account_number_counters")
