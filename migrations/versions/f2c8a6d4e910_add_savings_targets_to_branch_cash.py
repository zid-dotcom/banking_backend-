"""Add Savings accounts as daily cash transaction targets.

Revision ID: f2c8a6d4e910
Revises: e4b7c9d2a631
Create Date: 2026-12-15
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision: str = "f2c8a6d4e910"
down_revision: Union[str, Sequence[str], None] = "e4b7c9d2a631"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    connection = op.get_bind()
    inspector = inspect(connection)
    columns = {
        column["name"]
        for column in inspector.get_columns("branch_cash_transactions")
    }
    investment_column = next(
        (
            column
            for column in inspector.get_columns("branch_cash_transactions")
            if column["name"] == "investment_enrollment_id"
        ),
        None,
    )
    type_constraint = next(
        (
            constraint
            for constraint in inspector.get_check_constraints(
                "branch_cash_transactions"
            )
            if constraint["name"] == "ck_branch_cash_transactions_type"
        ),
        None,
    )
    type_expression = (
        (type_constraint["sqltext"] or "").lower()
        if type_constraint
        else ""
    )
    target_constraint_exists = any(
        constraint["name"] == "ck_branch_cash_transactions_target"
        for constraint in inspector.get_check_constraints(
            "branch_cash_transactions"
        )
    )
    needs_type_update = (
        "deposit" not in type_expression or "withdrawal" not in type_expression
    )
    if (
        "savings_account_id" not in columns
        or "balance_after" not in columns
        or (investment_column is not None and not investment_column["nullable"])
        or needs_type_update
        or not target_constraint_exists
    ):
        with op.batch_alter_table("branch_cash_transactions") as batch_op:
            if investment_column is not None and not investment_column["nullable"]:
                batch_op.alter_column(
                    "investment_enrollment_id",
                    existing_type=sa.Integer(),
                    nullable=True,
                )
            if "savings_account_id" not in columns:
                batch_op.add_column(
                    sa.Column(
                        "savings_account_id",
                        sa.Integer(),
                        nullable=True,
                    )
                )
                batch_op.create_foreign_key(
                    "fk_branch_cash_transactions_savings_account",
                    "savings_accounts",
                    ["savings_account_id"],
                    ["id"],
                )
            if "balance_after" not in columns:
                batch_op.add_column(
                    sa.Column("balance_after", sa.Numeric(14, 2), nullable=True)
                )
            if needs_type_update and type_constraint:
                batch_op.drop_constraint(
                    "ck_branch_cash_transactions_type",
                    type_="check",
                )
            if needs_type_update:
                batch_op.create_check_constraint(
                    "ck_branch_cash_transactions_type",
                    "transaction_type IN ('deposit', 'withdrawal', 'investment_payment')",
                )
            if not target_constraint_exists:
                batch_op.create_check_constraint(
                    "ck_branch_cash_transactions_target",
                    "(transaction_type = 'investment_payment' "
                    "AND investment_enrollment_id IS NOT NULL "
                    "AND savings_account_id IS NULL) OR "
                    "(transaction_type IN ('deposit', 'withdrawal') "
                    "AND savings_account_id IS NOT NULL "
                    "AND investment_enrollment_id IS NULL)",
                )


def downgrade() -> None:
    """Keep the nullable compatibility column for legacy Savings-ledger databases."""
