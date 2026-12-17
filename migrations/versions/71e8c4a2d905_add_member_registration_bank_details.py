"""Add bank details to member registration settings.

Revision ID: 71e8c4a2d905
Revises: 4a71c6d9e203
Create Date: 2026-12-17
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "71e8c4a2d905"
down_revision: Union[str, Sequence[str], None] = "4a71c6d9e203"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "member_registration_settings",
        sa.Column("account_number", sa.String(length=34), nullable=True),
    )
    op.add_column(
        "member_registration_settings",
        sa.Column("ifsc_code", sa.String(length=11), nullable=True),
    )
    op.add_column(
        "member_registration_settings",
        sa.Column("bank_name", sa.String(length=150), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("member_registration_settings", "bank_name")
    op.drop_column("member_registration_settings", "ifsc_code")
    op.drop_column("member_registration_settings", "account_number")
