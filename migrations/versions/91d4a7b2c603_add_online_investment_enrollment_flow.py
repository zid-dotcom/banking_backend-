"""Add online investment enrollment payment and review stages.

Revision ID: 91d4a7b2c603
Revises: 71e8c4a2d905
Create Date: 2026-12-17
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "91d4a7b2c603"
down_revision: Union[str, Sequence[str], None] = "71e8c4a2d905"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("investment_enrollments") as batch_op:
        batch_op.drop_constraint(
            "ck_investment_enrollments_payment_method",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_investment_enrollments_payment_method",
            "payment_method IN ('cash', 'online')",
        )
        batch_op.add_column(sa.Column("payment_transaction_id", sa.String(120)))
        batch_op.add_column(sa.Column("payment_proof_key", sa.String(500)))
        batch_op.create_unique_constraint(
            "uq_investment_enrollments_payment_transaction_id",
            ["payment_transaction_id"],
        )

    with op.batch_alter_table("investment_enrollment_reviews") as batch_op:
        batch_op.drop_constraint(
            "ck_investment_enrollment_reviews_stage",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_investment_enrollment_reviews_decision",
            type_="check",
        )
        batch_op.alter_column(
            "stage",
            existing_type=sa.String(length=20),
            type_=sa.String(length=30),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "decision",
            existing_type=sa.String(length=20),
            type_=sa.String(length=30),
            existing_nullable=False,
        )
        batch_op.create_check_constraint(
            "ck_investment_enrollment_reviews_stage",
            "stage IN ('submission', 'cashier', 'accountant', 'manager', "
            "'online_accountant', 'district_forward', 'district_accountant', "
            "'branch_manager_forward')",
        )
        batch_op.create_check_constraint(
            "ck_investment_enrollment_reviews_decision",
            "decision IN ('received', 'not_received', 'approved', "
            "'not_approved', 'rejected', 'submitted', 'credited', "
            "'not_credited', 'forwarded_to_district', 'forwarded_to_manager')",
        )


def downgrade() -> None:
    with op.batch_alter_table("investment_enrollment_reviews") as batch_op:
        batch_op.drop_constraint(
            "ck_investment_enrollment_reviews_stage",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_investment_enrollment_reviews_decision",
            type_="check",
        )
        batch_op.alter_column(
            "stage",
            existing_type=sa.String(length=30),
            type_=sa.String(length=20),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "decision",
            existing_type=sa.String(length=30),
            type_=sa.String(length=20),
            existing_nullable=False,
        )
        batch_op.create_check_constraint(
            "ck_investment_enrollment_reviews_stage",
            "stage IN ('cashier', 'accountant', 'manager')",
        )
        batch_op.create_check_constraint(
            "ck_investment_enrollment_reviews_decision",
            "decision IN ('received', 'not_received', 'approved', "
            "'not_approved', 'rejected')",
        )

    with op.batch_alter_table("investment_enrollments") as batch_op:
        batch_op.drop_constraint(
            "uq_investment_enrollments_payment_transaction_id",
            type_="unique",
        )
        batch_op.drop_column("payment_proof_key")
        batch_op.drop_column("payment_transaction_id")
        batch_op.drop_constraint(
            "ck_investment_enrollments_payment_method",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_investment_enrollments_payment_method",
            "payment_method = 'cash'",
        )
