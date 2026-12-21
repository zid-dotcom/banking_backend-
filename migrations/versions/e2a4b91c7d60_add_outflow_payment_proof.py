"""Add private payment proof to branch bank outflows.

Revision ID: e2a4b91c7d60
Revises: c3f8a1d6b209
Create Date: 2026-12-21
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e2a4b91c7d60"
down_revision: Union[str, Sequence[str], None] = "c3f8a1d6b209"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "branch_bank_outflows",
        sa.Column("payment_proof_key", sa.String(length=300), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("branch_bank_outflows", "payment_proof_key")
