"""Widen Fixed Deposit review stage column.

Revision ID: e8a4c67f29d1
Revises: b0a6ddc33c94
Create Date: 2026-12-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e8a4c67f29d1"
down_revision: Union[str, Sequence[str], None] = "b0a6ddc33c94"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "fixed_deposit_application_reviews",
        "stage",
        existing_type=sa.String(length=20),
        type_=sa.String(length=30),
        existing_nullable=False,
    )


def downgrade() -> None:
    bind = op.get_bind()
    long_stages = bind.exec_driver_sql(
        "SELECT count(*) FROM fixed_deposit_application_reviews "
        "WHERE length(stage) > 20"
    ).scalar_one()
    if long_stages:
        raise RuntimeError(
            "Cannot narrow Fixed Deposit review stages while values longer than "
            "20 characters exist"
        )

    op.alter_column(
        "fixed_deposit_application_reviews",
        "stage",
        existing_type=sa.String(length=30),
        type_=sa.String(length=20),
        existing_nullable=False,
    )
