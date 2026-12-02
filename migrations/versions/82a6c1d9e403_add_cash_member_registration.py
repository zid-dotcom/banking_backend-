"""support cash member registrations and registration attribution

Revision ID: 82a6c1d9e403
Revises: c9d2a7f1e804
Create Date: 2026-12-02

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "82a6c1d9e403"
down_revision: Union[str, Sequence[str], None] = "c9d2a7f1e804"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not sa.inspect(op.get_bind()).has_table("member_applications"):
        return

    columns = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns("member_applications")
    }
    if "payment_method" not in columns:
        op.add_column(
            "member_applications",
            sa.Column("payment_method", sa.String(length=20), nullable=True),
        )
    op.execute(
        "UPDATE member_applications SET payment_method = 'online' "
        "WHERE payment_method IS NULL"
    )

    columns = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns("member_applications")
    }
    additions = (
        ("registered_by_referral_code", sa.String(length=20)),
        ("registered_by_staff_code", sa.String(length=50)),
        ("registered_by_name", sa.String(length=150)),
        ("registered_by_role", sa.String(length=50)),
        ("cash_received_by_user_id", sa.Integer()),
        ("cash_received_at", sa.DateTime()),
    )
    for name, column_type in additions:
        if name not in columns:
            op.add_column(
                "member_applications",
                sa.Column(name, column_type, nullable=True),
            )

    inspector = sa.inspect(op.get_bind())
    existing_checks = {
        constraint["name"]
        for constraint in inspector.get_check_constraints("member_applications")
    }
    with op.batch_alter_table("member_applications") as batch_op:
        if "ck_member_applications_payment_status" in existing_checks:
            batch_op.drop_constraint(
                "ck_member_applications_payment_status",
                type_="check",
            )
        if "ck_member_applications_payment_method" in existing_checks:
            batch_op.drop_constraint(
                "ck_member_applications_payment_method",
                type_="check",
            )
        batch_op.alter_column(
            "payment_method",
            existing_type=sa.String(length=20),
            nullable=False,
        )
        batch_op.alter_column(
            "payment_transaction_id",
            existing_type=sa.String(length=120),
            nullable=True,
        )
        batch_op.alter_column(
            "payment_proof_key",
            existing_type=sa.String(length=300),
            nullable=True,
        )
        batch_op.create_check_constraint(
            "ck_member_applications_payment_method",
            "payment_method IN ('online', 'cash')",
        )
        batch_op.create_check_constraint(
            "ck_member_applications_payment_status",
            "payment_status IN ('pending_verification', 'received', 'credited', 'rejected')",
        )
        existing_forekeys = {
            constraint["name"]
            for constraint in inspector.get_foreign_keys("member_applications")
        }
        if "fk_member_applications_cash_received_by_users" not in existing_forekeys:
            batch_op.create_foreign_key(
                "fk_member_applications_cash_received_by_users",
                "users",
                ["cash_received_by_user_id"],
                ["id"],
            )


def downgrade() -> None:
    if not sa.inspect(op.get_bind()).has_table("member_applications"):
        return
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
        if "ck_member_applications_payment_method" in checks:
            batch_op.drop_constraint(
                "ck_member_applications_payment_method",
                type_="check",
            )
        if "fk_member_applications_cash_received_by_users" in foreign_keys:
            batch_op.drop_constraint(
                "fk_member_applications_cash_received_by_users",
                type_="foreignkey",
            )
        batch_op.create_check_constraint(
            "ck_member_applications_payment_status",
            "payment_status IN ('pending_verification', 'credited', 'rejected')",
        )
        batch_op.alter_column(
            "payment_transaction_id",
            existing_type=sa.String(length=120),
            nullable=False,
        )
        batch_op.alter_column(
            "payment_proof_key",
            existing_type=sa.String(length=300),
            nullable=False,
        )
        for name in (
            "cash_received_at",
            "cash_received_by_user_id",
            "registered_by_role",
            "registered_by_name",
            "registered_by_staff_code",
            "registered_by_referral_code",
            "payment_method",
        ):
            if name in columns:
                batch_op.drop_column(name)
