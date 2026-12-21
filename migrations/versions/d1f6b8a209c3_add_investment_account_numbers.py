"""Add account numbers to approved investment enrollments.

Revision ID: d1f6b8a209c3
Revises: c0d8e2f17a64
Create Date: 2026-12-21
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d1f6b8a209c3"
down_revision: Union[str, Sequence[str], None] = "c0d8e2f17a64"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("investment_enrollments") as batch_op:
        batch_op.add_column(
            sa.Column("account_number", sa.String(length=16), nullable=True)
        )
        batch_op.create_unique_constraint(
            "uq_investment_enrollments_account_number",
            ["account_number"],
        )

    with op.batch_alter_table("account_number_counters") as batch_op:
        batch_op.drop_constraint(
            "ck_account_number_counters_product_type",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_account_number_counters_product_type",
            "product_type IN ('savings', 'fixed_deposit', "
            "'recurring_deposit', 'investment')",
        )


def downgrade() -> None:
    bind = op.get_bind()
    existing_numbers = bind.execute(
        sa.text(
            "SELECT count(*) FROM investment_enrollments "
            "WHERE account_number IS NOT NULL"
        )
    ).scalar_one()
    investment_counters = bind.execute(
        sa.text(
            "SELECT count(*) FROM account_number_counters "
            "WHERE product_type = 'investment'"
        )
    ).scalar_one()
    if existing_numbers or investment_counters:
        raise RuntimeError(
            "Cannot downgrade while investment account numbers or counters exist"
        )

    with op.batch_alter_table("account_number_counters") as batch_op:
        batch_op.drop_constraint(
            "ck_account_number_counters_product_type",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_account_number_counters_product_type",
            "product_type IN ('savings', 'fixed_deposit', 'recurring_deposit')",
        )

    with op.batch_alter_table("investment_enrollments") as batch_op:
        batch_op.drop_constraint(
            "uq_investment_enrollments_account_number",
            type_="unique",
        )
        batch_op.drop_column("account_number")
