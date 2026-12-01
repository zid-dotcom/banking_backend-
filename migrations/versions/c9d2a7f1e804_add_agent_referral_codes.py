"""add collection agent referral codes

Revision ID: c9d2a7f1e804
Revises: 71c4a8d9f203
Create Date: 2026-12-01

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c9d2a7f1e804"
down_revision: Union[str, Sequence[str], None] = "71c4a8d9f203"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "referral_code" not in {
        column["name"] for column in inspector.get_columns("users")
    }:
        op.add_column("users", sa.Column("referral_code", sa.String(20), nullable=True))
    if not any(
        index["name"] == "uq_users_referral_code"
        for index in sa.inspect(op.get_bind()).get_indexes("users")
    ):
        op.create_index("uq_users_referral_code", "users", ["referral_code"], unique=True)

    inspector = sa.inspect(op.get_bind())
    application_columns = {
        column["name"] for column in inspector.get_columns("member_applications")
    }
    with op.batch_alter_table("member_applications") as batch_op:
        if "referral_code" not in application_columns:
            batch_op.add_column(sa.Column("referral_code", sa.String(20), nullable=True))
        if "referred_by_user_id" not in application_columns:
            batch_op.add_column(
                sa.Column("referred_by_user_id", sa.Integer(), nullable=True)
            )
            batch_op.create_foreign_key(
                "fk_member_applications_referred_by_user_users",
                "users",
                ["referred_by_user_id"],
                ["id"],
            )


def downgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("member_applications"):
        columns = {
            column["name"]
            for column in sa.inspect(op.get_bind()).get_columns("member_applications")
        }
        with op.batch_alter_table("member_applications") as batch_op:
            if "referred_by_user_id" in columns:
                batch_op.drop_column("referred_by_user_id")
            if "referral_code" in columns:
                batch_op.drop_column("referral_code")

    if sa.inspect(op.get_bind()).has_table("users"):
        if any(
            index["name"] == "uq_users_referral_code"
            for index in sa.inspect(op.get_bind()).get_indexes("users")
        ):
            op.drop_index("uq_users_referral_code", table_name="users")
        if "referral_code" in {
            column["name"]
            for column in sa.inspect(op.get_bind()).get_columns("users")
        }:
            op.drop_column("users", "referral_code")
