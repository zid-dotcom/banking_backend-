"""create member logins

Revision ID: a7b3d9e2c610
Revises: fe6a13d47b20
Create Date: 2026-12-08 11:58:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a7b3d9e2c610"
down_revision: Union[str, Sequence[str], None] = "fe6a13d47b20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "member_logins",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("member_application_id", sa.Integer(), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("activation_code_hash", sa.String(length=64), nullable=True),
        sa.Column("activation_expires_at", sa.DateTime(), nullable=True),
        sa.Column("activation_issued_by_user_id", sa.Integer(), nullable=True),
        sa.Column("activation_issued_at", sa.DateTime(), nullable=True),
        sa.Column("activated_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["activation_issued_by_user_id"],
            ["users.id"],
            name="fk_member_logins_issued_by_users",
        ),
        sa.ForeignKeyConstraint(
            ["member_application_id"],
            ["member_applications.id"],
            name="fk_member_logins_member_application_id_member_applications",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "member_application_id",
            name="uq_member_logins_member_application_id",
        ),
    )


def downgrade() -> None:
    op.drop_table("member_logins")
