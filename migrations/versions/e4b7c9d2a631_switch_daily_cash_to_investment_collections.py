"""Support investment collections in the daily cash ledger.

Revision ID: e4b7c9d2a631
Revises: da91be703c42
Create Date: 2026-12-14
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision: str = "e4b7c9d2a631"
down_revision: Union[str, Sequence[str], None] = "da91be703c42"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    connection = op.get_bind()
    columns = {
        column["name"]
        for column in inspect(connection).get_columns("branch_cash_transactions")
    }
    if "investment_enrollment_id" not in columns:
        if "savings_account_id" not in columns:
            raise RuntimeError(
                "branch_cash_transactions has neither the legacy Savings column "
                "nor the investment enrollment column"
            )
        with op.batch_alter_table("branch_cash_transactions") as batch_op:
            batch_op.add_column(
                sa.Column("investment_enrollment_id", sa.Integer(), nullable=True)
            )
            batch_op.alter_column(
                "savings_account_id",
                existing_type=sa.Integer(),
                nullable=True,
            )
            batch_op.drop_constraint(
                "ck_branch_cash_transactions_type",
                type_="check",
            )
            batch_op.create_check_constraint(
                "ck_branch_cash_transactions_type",
                "transaction_type IN ('deposit', 'withdrawal', 'investment_payment')",
            )
            batch_op.create_foreign_key(
                "fk_branch_cash_transactions_investment_enrollment",
                "investment_enrollments",
                ["investment_enrollment_id"],
                ["id"],
            )

    tables = set(inspect(connection).get_table_names())
    if "investment_enrollment_payments" not in tables:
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


def downgrade() -> None:
    connection = op.get_bind()
    columns = {
        column["name"]
        for column in inspect(connection).get_columns("branch_cash_transactions")
    }
    if "savings_account_id" not in columns:
        return

    investment_transaction_count = connection.execute(
        sa.text(
            "SELECT count(*) FROM branch_cash_transactions "
            "WHERE investment_enrollment_id IS NOT NULL"
        )
    ).scalar_one()
    if investment_transaction_count:
        raise RuntimeError(
            "Cannot downgrade while investment cash transactions exist; "
            "export or remove them first."
        )

    tables = set(inspect(connection).get_table_names())
    if "investment_enrollment_payments" in tables:
        op.drop_index(
            "ix_investment_enrollment_payments_enrollment",
            table_name="investment_enrollment_payments",
        )
        op.drop_table("investment_enrollment_payments")

    with op.batch_alter_table("branch_cash_transactions") as batch_op:
        batch_op.drop_constraint(
            "fk_branch_cash_transactions_investment_enrollment",
            type_="foreignkey",
        )
        batch_op.drop_constraint(
            "ck_branch_cash_transactions_type",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_branch_cash_transactions_type",
            "transaction_type IN ('deposit', 'withdrawal')",
        )
        batch_op.drop_column("investment_enrollment_id")
        batch_op.alter_column(
            "savings_account_id",
            existing_type=sa.Integer(),
            nullable=False,
        )
