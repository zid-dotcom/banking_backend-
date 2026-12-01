"""add member registration settings

Revision ID: 5b91e4c7a20d
Revises: 4f7c2d9a1b6e
Create Date: 2026-12-01

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "5b91e4c7a20d"
down_revision: Union[str, Sequence[str], None] = "4f7c2d9a1b6e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("member_registration_settings"):
        return
    op.create_table(
        "member_registration_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("membership_fee", sa.Numeric(12, 2), nullable=False),
        sa.Column("qr_image_url", sa.String(length=1000), nullable=False),
        sa.Column("updated_by", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name="fk_member_registration_settings_updated_by_users",
        ),
        sa.CheckConstraint("id = 1", name="ck_member_registration_settings_singleton"),
        sa.CheckConstraint(
            "membership_fee > 0",
            name="ck_member_registration_fee_positive",
        ),
    )


def downgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("member_registration_settings"):
        op.drop_table("member_registration_settings")
