"""Add bank movements and same-day cash replenishments.

Revision ID: c4e8a1b7d930
Revises: b8d4e2a691f0
Create Date: 2026-12-18
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4e8a1b7d930"
down_revision: Union[str, Sequence[str], None] = "b8d4e2a691f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_OLD_AUDIT_EVENTS = (
    "'holiday_marked', 'opening_submitted', 'opening_updated', "
    "'opening_accepted', 'opening_rejected', 'transaction_submitted', "
    "'transaction_verified', 'transaction_rejected', 'closing_submitted', "
    "'closing_returned', 'closing_approved'"
)
_NEW_AUDIT_EVENTS = (
    "'holiday_marked', 'opening_submitted', 'opening_updated', "
    "'opening_accepted', 'opening_rejected', 'additional_opening_submitted', "
    "'additional_opening_accepted', 'additional_opening_rejected', "
    "'transaction_submitted', 'transaction_verified', 'transaction_rejected', "
    "'closing_submitted', 'closing_returned', 'closing_approved'"
)


def upgrade() -> None:
    op.create_table(
        "branch_bank_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("branch_bank_account_id", sa.Integer(), nullable=False),
        sa.Column("cash_day_id", sa.Integer(), nullable=True),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("transaction_type", sa.String(length=40), nullable=False),
        sa.Column("direction", sa.String(length=10), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("balance_after", sa.Numeric(14, 2), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "direction IN ('credit', 'debit')",
            name="ck_branch_bank_transactions_direction",
        ),
        sa.CheckConstraint(
            "amount >= 0",
            name="ck_branch_bank_transactions_amount",
        ),
        sa.CheckConstraint(
            "balance_after >= 0",
            name="ck_branch_bank_transactions_balance_after",
        ),
        sa.ForeignKeyConstraint(
            ["branch_bank_account_id"],
            ["branch_bank_accounts.id"],
            name="fk_branch_bank_transactions_account_id",
        ),
        sa.ForeignKeyConstraint(
            ["cash_day_id"],
            ["branch_cash_days.id"],
            name="fk_branch_bank_transactions_cash_day_id",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name="fk_branch_bank_transactions_actor_user_id_users",
        ),
        sa.UniqueConstraint(
            "source_type",
            "source_id",
            name="uq_branch_bank_transactions_source",
        ),
    )
    op.create_index(
        "ix_branch_bank_transactions_account_date",
        "branch_bank_transactions",
        ["branch_bank_account_id", "business_date", "created_at"],
    )

    bind = op.get_bind()
    accounts = sa.table(
        "branch_bank_accounts",
        sa.column("id", sa.Integer()),
    )
    credits = sa.table(
        "branch_bank_credits",
        sa.column("id", sa.Integer()),
        sa.column("branch_bank_account_id", sa.Integer()),
        sa.column("amount", sa.Numeric(14, 2)),
        sa.column("balance_after", sa.Numeric(14, 2)),
        sa.column("credited_by_user_id", sa.Integer()),
        sa.column("note", sa.Text()),
        sa.column("created_at", sa.DateTime()),
    )
    old_credits = (
        sa.select(
            credits.c.branch_bank_account_id,
            sa.null(),
            sa.literal("super_admin_credit"),
            credits.c.id,
            sa.literal("super_admin_credit"),
            sa.literal("credit"),
            credits.c.amount,
            credits.c.balance_after,
            sa.func.date(credits.c.created_at),
            credits.c.credited_by_user_id,
            credits.c.note,
            credits.c.created_at,
        )
        .select_from(
            credits.join(
                accounts,
                accounts.c.id == credits.c.branch_bank_account_id,
            )
        )
    )
    op.get_bind().execute(
        sa.table(
            "branch_bank_transactions",
            sa.column("branch_bank_account_id"),
            sa.column("cash_day_id"),
            sa.column("source_type"),
            sa.column("source_id"),
            sa.column("transaction_type"),
            sa.column("direction"),
            sa.column("amount"),
            sa.column("balance_after"),
            sa.column("business_date"),
            sa.column("actor_user_id"),
            sa.column("note"),
            sa.column("created_at"),
        )
        .insert()
        .from_select(
            [
                "branch_bank_account_id",
                "cash_day_id",
                "source_type",
                "source_id",
                "transaction_type",
                "direction",
                "amount",
                "balance_after",
                "business_date",
                "actor_user_id",
                "note",
                "created_at",
            ],
            old_credits,
        )
    )

    op.create_table(
        "branch_cash_day_additional_openings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cash_day_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
            server_default="awaiting_cashier",
        ),
        sa.Column("submitted_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "submitted_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "amount > 0",
            name="ck_branch_cash_day_additional_openings_amount",
        ),
        sa.CheckConstraint(
            "status IN ('awaiting_cashier', 'accepted', 'rejected')",
            name="ck_branch_cash_day_additional_openings_status",
        ),
        sa.ForeignKeyConstraint(
            ["cash_day_id"],
            ["branch_cash_days.id"],
            name="fk_branch_cash_day_additional_openings_cash_day_id",
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by_user_id"],
            ["users.id"],
            name="fk_branch_cash_day_additional_openings_submitted_by",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
            name="fk_branch_cash_day_additional_openings_reviewed_by",
        ),
    )
    op.create_index(
        "ix_branch_cash_day_additional_openings_day_status",
        "branch_cash_day_additional_openings",
        ["cash_day_id", "status", "id"],
    )

    with op.batch_alter_table("branch_cash_day_audits") as batch_op:
        batch_op.drop_constraint("ck_branch_cash_day_audits_event", type_="check")
        batch_op.create_check_constraint(
            "ck_branch_cash_day_audits_event",
            f"event_type IN ({_NEW_AUDIT_EVENTS})",
        )


def downgrade() -> None:
    with op.batch_alter_table("branch_cash_day_audits") as batch_op:
        batch_op.drop_constraint("ck_branch_cash_day_audits_event", type_="check")
        batch_op.create_check_constraint(
            "ck_branch_cash_day_audits_event",
            f"event_type IN ({_OLD_AUDIT_EVENTS})",
        )
    op.drop_index(
        "ix_branch_cash_day_additional_openings_day_status",
        table_name="branch_cash_day_additional_openings",
    )
    op.drop_table("branch_cash_day_additional_openings")
    op.drop_index(
        "ix_branch_bank_transactions_account_date",
        table_name="branch_bank_transactions",
    )
    op.drop_table("branch_bank_transactions")
