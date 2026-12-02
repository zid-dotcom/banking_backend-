"""add staged cash membership review

Revision ID: 6d31a8f4c902
Revises: 2ae8c4f1d703
Create Date: 2026-12-02

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "6d31a8f4c902"
down_revision: Union[str, Sequence[str], None] = "2ae8c4f1d703"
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
        ("cashier_reviewed_by_user_id", sa.Integer()),
        ("cashier_reviewed_at", sa.DateTime()),
        ("cashier_review_note", sa.Text()),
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
            "'district_not_credited', 'not_credited', 'received', 'credited', "
            "'rejected', 'cash_pending_cashier', 'cash_not_received', "
            "'cash_received', 'cash_approved')",
        )
        if "fk_member_applications_cashier_reviewed_by_users" not in foreign_keys:
            batch_op.create_foreign_key(
                "fk_member_applications_cashier_reviewed_by_users",
                "users",
                ["cashier_reviewed_by_user_id"],
                ["id"],
            )

    op.execute(
        "UPDATE member_applications "
        "SET payment_status = 'cash_pending_cashier', "
        "application_status = 'payment_pending', "
        "cash_received_by_user_id = NULL, cash_received_at = NULL "
        "WHERE payment_method = 'cash' AND payment_status = 'received'"
    )


def downgrade() -> None:
    if not sa.inspect(op.get_bind()).has_table("member_applications"):
        return
    op.execute(
        "UPDATE member_applications SET payment_status = 'received' "
        "WHERE payment_status IN ('cash_pending_cashier', 'cash_not_received', "
        "'cash_received', 'cash_approved')"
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
            "payment_status IN ('pending_verification', "
            "'awaiting_district_verification', 'district_credited', "
            "'district_not_credited', 'not_credited', 'received', "
            "'credited', 'rejected')",
        )
        if "fk_member_applications_cashier_reviewed_by_users" in foreign_keys:
            batch_op.drop_constraint(
                "fk_member_applications_cashier_reviewed_by_users",
                type_="foreignkey",
            )
        for name in (
            "cashier_review_note",
            "cashier_reviewed_at",
            "cashier_reviewed_by_user_id",
        ):
            if name in columns:
                batch_op.drop_column(name)
