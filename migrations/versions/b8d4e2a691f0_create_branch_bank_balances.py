"""Create branch bank balances and credit history.

Revision ID: b8d4e2a691f0
Revises: a3c8f19d7e24
Create Date: 2026-12-18
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b8d4e2a691f0"
down_revision: Union[str, Sequence[str], None] = "a3c8f19d7e24"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "branch_bank_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("branch_office_id", sa.Integer(), nullable=False),
        sa.Column(
            "balance",
            sa.Numeric(14, 2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "balance >= 0",
            name="ck_branch_bank_accounts_balance",
        ),
        sa.ForeignKeyConstraint(
            ["branch_office_id"],
            ["offices.id"],
            name="fk_branch_bank_accounts_branch_office_id_offices",
        ),
        sa.UniqueConstraint(
            "branch_office_id",
            name="uq_branch_bank_accounts_branch_office_id",
        ),
    )
    op.create_table(
        "branch_bank_credits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("branch_bank_account_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("balance_after", sa.Numeric(14, 2), nullable=False),
        sa.Column("credited_by_user_id", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "amount >= 0",
            name="ck_branch_bank_credits_amount",
        ),
        sa.CheckConstraint(
            "balance_after >= 0",
            name="ck_branch_bank_credits_balance_after",
        ),
        sa.ForeignKeyConstraint(
            ["branch_bank_account_id"],
            ["branch_bank_accounts.id"],
            name="fk_branch_bank_credits_account_id",
        ),
        sa.ForeignKeyConstraint(
            ["credited_by_user_id"],
            ["users.id"],
            name="fk_branch_bank_credits_credited_by_user_id_users",
        ),
    )
    op.create_index(
        "ix_branch_bank_credits_account_created",
        "branch_bank_credits",
        ["branch_bank_account_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_branch_bank_credits_account_created",
        table_name="branch_bank_credits",
    )
    op.drop_table("branch_bank_credits")
    op.drop_table("branch_bank_accounts")
