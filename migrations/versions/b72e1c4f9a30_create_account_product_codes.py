"""create immutable account product bank codes

Revision ID: b72e1c4f9a30
Revises: 91d7a4c26e10
Create Date: 2026-12-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b72e1c4f9a30"
down_revision: Union[str, Sequence[str], None] = "91d7a4c26e10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "account_product_codes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_type", sa.String(length=30), nullable=False),
        sa.Column("bank_code", sa.String(length=2), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_account_product_codes_created_by_users",
        ),
        sa.UniqueConstraint(
            "product_type",
            name="uq_account_product_codes_product_type",
        ),
        sa.UniqueConstraint(
            "bank_code",
            name="uq_account_product_codes_bank_code",
        ),
        sa.CheckConstraint(
            "product_type IN ('savings', 'fixed_deposit', 'recurring_deposit')",
            name="ck_account_product_codes_product_type",
        ),
    )


def downgrade() -> None:
    op.drop_table("account_product_codes")
