"""extend share workflow audit for online payments

Revision ID: fe6a13d47b20
Revises: ea73b19c4f26
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "fe6a13d47b20"
down_revision: Union[str, Sequence[str], None] = "ea73b19c4f26"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("share_workflow_reviews") as batch_op:
        batch_op.drop_constraint(
            "ck_share_workflow_reviews_stage",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_share_workflow_reviews_decision",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_share_workflow_reviews_stage",
            "stage IN ('submission', 'cashier', 'accountant', "
            "'online_accountant', 'district_forward', 'district_accountant', "
            "'branch_manager_forward', 'branch_manager')",
        )
        batch_op.create_check_constraint(
            "ck_share_workflow_reviews_decision",
            "decision IN ('submitted', 'received', 'not_received', 'credited', "
            "'not_credited', 'forwarded_to_district', 'forwarded_to_manager', "
            "'approved', 'rejected')",
        )


def downgrade() -> None:
    with op.batch_alter_table("share_workflow_reviews") as batch_op:
        batch_op.drop_constraint(
            "ck_share_workflow_reviews_stage",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_share_workflow_reviews_decision",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_share_workflow_reviews_stage",
            "stage IN ('submission', 'cashier', 'accountant', "
            "'branch_manager_forward', 'branch_manager')",
        )
        batch_op.create_check_constraint(
            "ck_share_workflow_reviews_decision",
            "decision IN ('submitted', 'received', 'not_received', 'credited', "
            "'not_credited', 'forwarded_to_manager', 'approved', 'rejected')",
        )
