"""Add persistent per-branch daily Savings withdrawal limits.

Revision ID: 4a71c6d9e203
Revises: 2d9a7f3c1b65
Create Date: 2026-12-16
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4a71c6d9e203"
down_revision: Union[str, Sequence[str], None] = "2d9a7f3c1b65"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "branch_savings_withdrawal_limits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("branch_office_id", sa.Integer(), nullable=False),
        sa.Column("daily_limit", sa.Numeric(14, 2), nullable=False),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "daily_limit > 0",
            name="ck_branch_savings_withdrawal_limits_positive",
        ),
        sa.ForeignKeyConstraint(["branch_office_id"], ["offices.id"]),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"]),
        sa.UniqueConstraint(
            "branch_office_id",
            name="uq_branch_savings_withdrawal_limits_branch",
        ),
    )


def downgrade() -> None:
    op.drop_table("branch_savings_withdrawal_limits")
