"""Extend fixed-deposit scheme configuration.

Revision ID: f1a9c7d2e604
Revises: e8f4c2a190d7
Create Date: 2026-12-19
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f1a9c7d2e604"
down_revision: Union[str, Sequence[str], None] = "e8f4c2a190d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "deposit_schemes",
        sa.Column(
            "interest_payout_frequency",
            sa.String(length=20),
            nullable=False,
            server_default="maturity",
        ),
    )
    op.add_column(
        "deposit_schemes",
        sa.Column(
            "auto_renewal_allowed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "deposit_schemes",
        sa.Column(
            "loan_against_deposit_allowed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "deposit_schemes",
        sa.Column(
            "nominee_facility",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    with op.batch_alter_table("deposit_schemes") as batch_op:
        batch_op.create_check_constraint(
            "ck_deposit_schemes_interest_payout_frequency",
            "interest_payout_frequency IN ('monthly', 'quarterly', 'maturity')",
        )


def downgrade() -> None:
    with op.batch_alter_table("deposit_schemes") as batch_op:
        batch_op.drop_constraint(
            "ck_deposit_schemes_interest_payout_frequency",
            type_="check",
        )
    op.drop_column("deposit_schemes", "nominee_facility")
    op.drop_column("deposit_schemes", "loan_against_deposit_allowed")
    op.drop_column("deposit_schemes", "auto_renewal_allowed")
    op.drop_column("deposit_schemes", "interest_payout_frequency")
