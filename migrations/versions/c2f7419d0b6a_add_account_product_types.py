"""add configurable account product types

Revision ID: c2f7419d0b6a
Revises: a7b3d9e2c610
Create Date: 2026-12-09

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c2f7419d0b6a"
down_revision: Union[str, Sequence[str], None] = "a7b3d9e2c610"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_BUILT_IN_PRODUCT_TYPES = ("savings", "fixed_deposit", "recurring_deposit")


def upgrade() -> None:
    op.create_table(
        "account_product_types",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_type", sa.String(length=30), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_account_product_types_created_by_users",
        ),
        sa.UniqueConstraint(
            "product_type",
            name="uq_account_product_types_product_type",
        ),
    )

    product_types = sa.table(
        "account_product_types",
        sa.column("product_type", sa.String()),
        sa.column("display_name", sa.String()),
    )
    op.bulk_insert(
        product_types,
        [
            {"product_type": "savings", "display_name": "Savings"},
            {"product_type": "fixed_deposit", "display_name": "Fixed Deposit"},
            {
                "product_type": "recurring_deposit",
                "display_name": "Recurring Deposit",
            },
        ],
    )

    with op.batch_alter_table("account_product_codes") as batch_op:
        batch_op.drop_constraint(
            "ck_account_product_codes_product_type",
            type_="check",
        )


def downgrade() -> None:
    bind = op.get_bind()
    custom_code = bind.execute(
        sa.text(
            "SELECT 1 FROM account_product_codes "
            "WHERE product_type NOT IN "
            "('savings', 'fixed_deposit', 'recurring_deposit') LIMIT 1"
        )
    ).first()
    custom_type = bind.execute(
        sa.text(
            "SELECT 1 FROM account_product_types "
            "WHERE product_type NOT IN "
            "('savings', 'fixed_deposit', 'recurring_deposit') LIMIT 1"
        )
    ).first()
    if custom_code or custom_type:
        raise RuntimeError(
            "Cannot downgrade while custom account product types or bank codes exist"
        )

    with op.batch_alter_table("account_product_codes") as batch_op:
        batch_op.create_check_constraint(
            "ck_account_product_codes_product_type",
            "product_type IN ('savings', 'fixed_deposit', 'recurring_deposit')",
        )
    op.drop_table("account_product_types")
