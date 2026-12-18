"""Add auditable Accountant branch bank outflows.

Revision ID: e8f4c2a190d7
Revises: c4e8a1b7d930
Create Date: 2026-12-18
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e8f4c2a190d7"
down_revision: Union[str, Sequence[str], None] = "c4e8a1b7d930"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "branch_bank_outflows",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("branch_office_id", sa.Integer(), nullable=False),
        sa.Column("bank_transaction_id", sa.Integer(), nullable=True),
        sa.Column("transaction_type", sa.String(length=40), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column(
            "destination_account_number",
            sa.String(length=80),
            nullable=True,
        ),
        sa.Column("utr_number", sa.String(length=120), nullable=True),
        sa.Column("payee_name", sa.String(length=150), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("submitted_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "submitted_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "transaction_type IN ('head_office_transfer', 'staff_salary', "
            "'other_expense')",
            name="ck_branch_bank_outflows_type",
        ),
        sa.CheckConstraint(
            "amount > 0",
            name="ck_branch_bank_outflows_amount",
        ),
        sa.CheckConstraint(
            "transaction_type != 'head_office_transfer' OR "
            "destination_account_number IS NOT NULL",
            name="ck_branch_bank_outflows_head_office_account",
        ),
        sa.ForeignKeyConstraint(
            ["branch_office_id"],
            ["offices.id"],
            name="fk_branch_bank_outflows_branch_office_id_offices",
        ),
        sa.ForeignKeyConstraint(
            ["bank_transaction_id"],
            ["branch_bank_transactions.id"],
            name="fk_branch_bank_outflows_bank_transaction_id",
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by_user_id"],
            ["users.id"],
            name="fk_branch_bank_outflows_submitted_by_user_id_users",
        ),
        sa.UniqueConstraint(
            "bank_transaction_id",
            name="uq_branch_bank_outflows_bank_transaction",
        ),
    )
    op.create_index(
        "ix_branch_bank_outflows_branch_date",
        "branch_bank_outflows",
        ["branch_office_id", "business_date", "submitted_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_branch_bank_outflows_branch_date",
        table_name="branch_bank_outflows",
    )
    op.drop_table("branch_bank_outflows")
