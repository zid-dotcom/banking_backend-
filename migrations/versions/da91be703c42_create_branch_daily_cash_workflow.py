"""Create branch daily cash opening, transactions, and closing workflow.

Revision ID: da91be703c42
Revises: b1e2c3d4f5a6
Create Date: 2026-12-14
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "da91be703c42"
down_revision: Union[str, Sequence[str], None] = "b1e2c3d4f5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "branch_cash_days",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("branch_office_id", sa.Integer(), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("opening_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("opening_submitted_by_user_id", sa.Integer(), nullable=True),
        sa.Column("opening_submitted_at", sa.DateTime(), nullable=True),
        sa.Column("opening_accepted_by_user_id", sa.Integer(), nullable=True),
        sa.Column("opening_accepted_at", sa.DateTime(), nullable=True),
        sa.Column("closing_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("closing_submitted_by_user_id", sa.Integer(), nullable=True),
        sa.Column("closing_submitted_at", sa.DateTime(), nullable=True),
        sa.Column("closing_approved_by_user_id", sa.Integer(), nullable=True),
        sa.Column("closing_approved_at", sa.DateTime(), nullable=True),
        sa.Column("holiday_reason", sa.Text(), nullable=True),
        sa.Column("holiday_marked_by_user_id", sa.Integer(), nullable=True),
        sa.Column("holiday_marked_at", sa.DateTime(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["branch_office_id"], ["offices.id"]),
        sa.ForeignKeyConstraint(
            ["opening_submitted_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["opening_accepted_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["closing_submitted_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["closing_approved_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["holiday_marked_by_user_id"],
            ["users.id"],
        ),
        sa.UniqueConstraint(
            "branch_office_id",
            "business_date",
            name="uq_branch_cash_days_branch_date",
        ),
        sa.CheckConstraint(
            "status IN ('holiday', 'awaiting_cashier', 'open', "
            "'awaiting_accountant', 'approved')",
            name="ck_branch_cash_days_status",
        ),
        sa.CheckConstraint(
            "opening_amount IS NULL OR opening_amount >= 0",
            name="ck_branch_cash_days_opening_amount",
        ),
        sa.CheckConstraint(
            "closing_amount IS NULL OR closing_amount >= 0",
            name="ck_branch_cash_days_closing_amount",
        ),
    )
    op.create_index(
        "ix_branch_cash_days_branch_status_date",
        "branch_cash_days",
        ["branch_office_id", "status", "business_date"],
    )

    op.create_table(
        "branch_cash_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("transaction_code", sa.String(length=40), nullable=False),
        sa.Column("cash_day_id", sa.Integer(), nullable=False),
        sa.Column("investment_enrollment_id", sa.Integer(), nullable=False),
        sa.Column("transaction_type", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("source_type", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("reference", sa.String(length=120), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("submitted_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "submitted_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["cash_day_id"], ["branch_cash_days.id"]),
        sa.ForeignKeyConstraint(
            ["investment_enrollment_id"],
            ["investment_enrollments.id"],
        ),
        sa.ForeignKeyConstraint(["submitted_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"]),
        sa.UniqueConstraint(
            "transaction_code",
            name="uq_branch_cash_transactions_code",
        ),
        sa.CheckConstraint(
            "transaction_type = 'investment_payment'",
            name="ck_branch_cash_transactions_type",
        ),
        sa.CheckConstraint(
            "source_type IN ('cashier', 'collection_agent')",
            name="ck_branch_cash_transactions_source",
        ),
        sa.CheckConstraint(
            "status IN ('pending_cashier', 'verified', 'rejected')",
            name="ck_branch_cash_transactions_status",
        ),
        sa.CheckConstraint(
            "amount > 0",
            name="ck_branch_cash_transactions_amount",
        ),
    )
    op.create_index(
        "ix_branch_cash_transactions_day_status",
        "branch_cash_transactions",
        ["cash_day_id", "status"],
    )

    op.create_table(
        "investment_enrollment_payments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enrollment_id", sa.Integer(), nullable=False),
        sa.Column("branch_cash_transaction_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("received_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["investment_enrollments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["branch_cash_transaction_id"],
            ["branch_cash_transactions.id"],
        ),
        sa.ForeignKeyConstraint(["received_by_user_id"], ["users.id"]),
        sa.UniqueConstraint(
            "branch_cash_transaction_id",
            name="uq_investment_enrollment_payments_cash_transaction",
        ),
        sa.CheckConstraint(
            "amount > 0",
            name="ck_investment_enrollment_payments_amount",
        ),
    )
    op.create_index(
        "ix_investment_enrollment_payments_enrollment",
        "investment_enrollment_payments",
        ["enrollment_id", "received_at", "id"],
    )

    op.create_table(
        "branch_cash_day_audits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cash_day_id", sa.Integer(), nullable=False),
        sa.Column("transaction_id", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["cash_day_id"], ["branch_cash_days.id"]),
        sa.ForeignKeyConstraint(
            ["transaction_id"],
            ["branch_cash_transactions.id"],
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"]),
        sa.CheckConstraint(
            "event_type IN ('holiday_marked', 'opening_submitted', "
            "'opening_updated', 'opening_accepted', 'opening_rejected', "
            "'transaction_submitted', 'transaction_verified', "
            "'transaction_rejected', 'closing_submitted', 'closing_returned', "
            "'closing_approved')",
            name="ck_branch_cash_day_audits_event",
        ),
    )
    op.create_index(
        "ix_branch_cash_day_audits_day_id",
        "branch_cash_day_audits",
        ["cash_day_id", "id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_branch_cash_day_audits_day_id",
        table_name="branch_cash_day_audits",
    )
    op.drop_table("branch_cash_day_audits")
    op.drop_index(
        "ix_investment_enrollment_payments_enrollment",
        table_name="investment_enrollment_payments",
    )
    op.drop_table("investment_enrollment_payments")
    op.drop_index(
        "ix_branch_cash_transactions_day_status",
        table_name="branch_cash_transactions",
    )
    op.drop_table("branch_cash_transactions")
    op.drop_index(
        "ix_branch_cash_days_branch_status_date",
        table_name="branch_cash_days",
    )
    op.drop_table("branch_cash_days")
