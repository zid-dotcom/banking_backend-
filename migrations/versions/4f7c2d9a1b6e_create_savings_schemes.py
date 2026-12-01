"""create savings schemes

Revision ID: 4f7c2d9a1b6e
Revises: 3d8a1f6c92b4
Create Date: 2026-12-01

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4f7c2d9a1b6e"
down_revision: Union[str, Sequence[str], None] = "3d8a1f6c92b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("savings_schemes"):
        return
    op.create_table(
        "savings_schemes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("min_opening_balance", sa.Numeric(14, 2), nullable=False),
        sa.Column("minimum_maintained_balance", sa.Numeric(14, 2), nullable=False),
        sa.Column("annual_interest_rate", sa.Numeric(6, 3), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_savings_schemes_created_by_users",
        ),
        sa.UniqueConstraint("code", name="uq_savings_schemes_code"),
        sa.CheckConstraint(
            "min_opening_balance >= 0",
            name="ck_savings_schemes_min_opening_balance",
        ),
        sa.CheckConstraint(
            "minimum_maintained_balance >= 0",
            name="ck_savings_schemes_minimum_maintained_balance",
        ),
        sa.CheckConstraint(
            "min_opening_balance >= minimum_maintained_balance",
            name="ck_savings_schemes_opening_balance",
        ),
        sa.CheckConstraint(
            "annual_interest_rate >= 0 AND annual_interest_rate <= 100",
            name="ck_savings_schemes_interest_rate",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_savings_schemes_status",
        ),
    )


def downgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("savings_schemes"):
        op.drop_table("savings_schemes")
