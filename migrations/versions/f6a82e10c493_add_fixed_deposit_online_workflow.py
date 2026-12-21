"""Extend Fixed Deposit reviews for online payment routing.

Revision ID: f6a82e10c493
Revises: d1f6b8a209c3
Create Date: 2026-12-21
"""

from typing import Sequence, Union

from alembic import op


revision: str = "f6a82e10c493"
down_revision: Union[str, Sequence[str], None] = "d1f6b8a209c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("fixed_deposit_application_reviews") as batch_op:
        batch_op.drop_constraint(
            "ck_fixed_deposit_application_reviews_stage",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_fixed_deposit_application_reviews_decision",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_fixed_deposit_application_reviews_stage",
            "stage IN ('cashier', 'accountant', 'manager', "
            "'online_accountant', 'district_forward', 'district_accountant', "
            "'branch_manager_forward')",
        )
        batch_op.create_check_constraint(
            "ck_fixed_deposit_application_reviews_decision",
            "decision IN ('received', 'not_received', 'approved', "
            "'not_approved', 'rejected', 'credited', 'not_credited', "
            "'forwarded_to_district', 'forwarded_to_manager')",
        )


def downgrade() -> None:
    bind = op.get_bind()
    online_reviews = bind.exec_driver_sql(
        "SELECT count(*) FROM fixed_deposit_application_reviews "
        "WHERE stage IN ('online_accountant', 'district_forward', "
        "'district_accountant', 'branch_manager_forward')"
    ).scalar_one()
    if online_reviews:
        raise RuntimeError(
            "Cannot downgrade while Fixed Deposit online workflow reviews exist"
        )

    with op.batch_alter_table("fixed_deposit_application_reviews") as batch_op:
        batch_op.drop_constraint(
            "ck_fixed_deposit_application_reviews_stage",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_fixed_deposit_application_reviews_decision",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_fixed_deposit_application_reviews_stage",
            "stage IN ('cashier', 'accountant', 'manager')",
        )
        batch_op.create_check_constraint(
            "ck_fixed_deposit_application_reviews_decision",
            "decision IN ('received', 'not_received', 'approved', "
            "'not_approved', 'rejected')",
        )
