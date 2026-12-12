"""Classify legacy member-registration shares correctly.

Revision ID: b1e2c3d4f5a6
Revises: ca24e9b71f36
Create Date: 2026-12-12
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b1e2c3d4f5a6"
down_revision: Union[str, Sequence[str], None] = "ca24e9b71f36"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE shares "
            "SET source_type = 'registration' "
            "WHERE source_type = 'purchase' "
            "AND share_number LIKE 'REG-%'"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE shares "
            "SET source_type = 'purchase' "
            "WHERE source_type = 'registration' "
            "AND share_number LIKE 'REG-%'"
        )
    )
