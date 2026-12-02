"""add online payment routing and manager approval audit fields

Revision ID: 2ae8c4f1d703
Revises: 82a6c1d9e403
Create Date: 2026-12-02

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "2ae8c4f1d703"
down_revision: Union[str, Sequence[str], None] = "82a6c1d9e403"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not sa.inspect(op.get_bind()).has_table("member_applications"):
        return

    columns = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns("member_applications")
    }
    new_columns = (
        ("district_forwarded_by_user_id", sa.Integer()),
        ("district_forwarded_at", sa.DateTime()),
        ("district_verified_by_user_id", sa.Integer()),
        ("district_verified_at", sa.DateTime()),
        ("district_verification_note", sa.Text()),
        ("branch_forwarded_to_manager_by_user_id", sa.Integer()),
        ("branch_forwarded_to_manager_at", sa.DateTime()),
    )
    for name, column_type in new_columns:
        if name not in columns:
            op.add_column(
                "member_applications",
                sa.Column(name, column_type, nullable=True),
            )

    inspector = sa.inspect(op.get_bind())
    checks = {
        constraint["name"]
        for constraint in inspector.get_check_constraints("member_applications")
    }
    foreign_keys = {
        constraint["name"]
        for constraint in inspector.get_foreign_keys("member_applications")
    }
    with op.batch_alter_table("member_applications") as batch_op:
        if "ck_member_applications_payment_status" in checks:
            batch_op.drop_constraint(
                "ck_member_applications_payment_status",
                type_="check",
            )
        batch_op.create_check_constraint(
            "ck_member_applications_payment_status",
            "payment_status IN ('pending_verification', "
            "'awaiting_district_verification', 'district_credited', "
            "'district_not_credited', 'not_credited', 'received', "
            "'credited', 'rejected')",
        )
        for name, column in (
            ("fk_member_applications_district_forwarded_by_users", "district_forwarded_by_user_id"),
            ("fk_member_applications_district_verified_by_users", "district_verified_by_user_id"),
            (
                "fk_member_applications_branch_forwarded_to_manager_by_users",
                "branch_forwarded_to_manager_by_user_id",
            ),
        ):
            if name not in foreign_keys:
                batch_op.create_foreign_key(
                    name,
                    "users",
                    [column],
                    ["id"],
                )


def downgrade() -> None:
    if not sa.inspect(op.get_bind()).has_table("member_applications"):
        return
    op.execute(
        "UPDATE member_applications SET payment_status = 'pending_verification' "
        "WHERE payment_status IN ('awaiting_district_verification', "
        "'district_credited', 'district_not_credited', 'not_credited')"
    )
    inspector = sa.inspect(op.get_bind())
    columns = {
        column["name"]
        for column in inspector.get_columns("member_applications")
    }
    checks = {
        constraint["name"]
        for constraint in inspector.get_check_constraints("member_applications")
    }
    foreign_keys = {
        constraint["name"]
        for constraint in inspector.get_foreign_keys("member_applications")
    }
    with op.batch_alter_table("member_applications") as batch_op:
        if "ck_member_applications_payment_status" in checks:
            batch_op.drop_constraint(
                "ck_member_applications_payment_status",
                type_="check",
            )
        batch_op.create_check_constraint(
            "ck_member_applications_payment_status",
            "payment_status IN ('pending_verification', 'received', "
            "'credited', 'rejected')",
        )
        for name in (
            "fk_member_applications_branch_forwarded_to_manager_by_users",
            "fk_member_applications_district_verified_by_users",
            "fk_member_applications_district_forwarded_by_users",
        ):
            if name in foreign_keys:
                batch_op.drop_constraint(name, type_="foreignkey")
        for name in (
            "branch_forwarded_to_manager_at",
            "branch_forwarded_to_manager_by_user_id",
            "district_verification_note",
            "district_verified_at",
            "district_verified_by_user_id",
            "district_forwarded_at",
            "district_forwarded_by_user_id",
        ):
            if name in columns:
                batch_op.drop_column(name)
