"""add staged online Savings payment verification

Revision ID: c67e3f12a904
Revises: 1f9425e3c60c
Create Date: 2026-12-04

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c67e3f12a904"
down_revision: Union[str, Sequence[str], None] = "1f9425e3c60c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("savings_cash_application_reviews") as batch_op:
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
        batch_op.drop_constraint("ck_savings_cash_reviews_stage", type_="check")
        batch_op.drop_constraint("ck_savings_cash_reviews_decision", type_="check")
        batch_op.create_check_constraint(
            "ck_savings_cash_reviews_stage",
            "stage IN ('cashier', 'accountant', 'manager', "
            "'online_accountant', 'district_forward', 'district_accountant', "
            "'branch_manager_forward')",
        )
        batch_op.create_check_constraint(
            "ck_savings_cash_reviews_decision",
            "decision IN ('received', 'not_received', 'approved', "
            "'not_approved', 'rejected', 'credited', 'not_credited', "
            "'forwarded_to_district', 'forwarded_to_manager')",
        )

    with op.batch_alter_table("savings_account_transactions") as batch_op:
        batch_op.alter_column(
            "cash_received_by_user_id",
            existing_type=sa.Integer(),
            nullable=True,
        )
        batch_op.add_column(
            sa.Column("funds_verified_by_user_id", sa.Integer(), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_savings_account_transactions_funds_verified_by",
            "users",
            ["funds_verified_by_user_id"],
            ["id"],
        )

    bind = op.get_bind()
    bind.execute(
        sa.text(
            "UPDATE savings_account_transactions "
            "SET funds_verified_by_user_id = cash_received_by_user_id "
            "WHERE funds_verified_by_user_id IS NULL"
        )
    )
    missing_verification_actor = bind.execute(
        sa.text(
            "SELECT 1 FROM savings_account_transactions "
            "WHERE funds_verified_by_user_id IS NULL LIMIT 1"
        )
    ).first()
    if missing_verification_actor:
        raise RuntimeError(
            "Cannot migrate opening deposits without a cash-receipt reviewer"
        )
    with op.batch_alter_table("savings_account_transactions") as batch_op:
        batch_op.alter_column(
            "funds_verified_by_user_id",
            existing_type=sa.Integer(),
            nullable=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    online_workflow_review = bind.execute(
        sa.text(
            "SELECT 1 FROM savings_cash_application_reviews "
            "WHERE stage IN ('online_accountant', 'district_forward', "
            "'district_accountant', 'branch_manager_forward') LIMIT 1"
        )
    ).first()
    if online_workflow_review:
        raise RuntimeError(
            "Cannot downgrade online Savings workflow history without losing "
            "its audit records"
        )
    online_opening_deposit = bind.execute(
        sa.text(
            "SELECT 1 FROM savings_account_transactions "
            "WHERE cash_received_by_user_id IS NULL LIMIT 1"
        )
    ).first()
    if online_opening_deposit:
        raise RuntimeError(
            "Cannot downgrade online Savings ledger entries without losing "
            "their payment-verification actor"
        )

    with op.batch_alter_table("savings_account_transactions") as batch_op:
        batch_op.drop_constraint(
            "fk_savings_account_transactions_funds_verified_by",
            type_="foreignkey",
        )
        batch_op.drop_column("funds_verified_by_user_id")
        batch_op.alter_column(
            "cash_received_by_user_id",
            existing_type=sa.Integer(),
            nullable=False,
        )

    with op.batch_alter_table("savings_cash_application_reviews") as batch_op:
        batch_op.drop_constraint("ck_savings_cash_reviews_stage", type_="check")
        batch_op.drop_constraint("ck_savings_cash_reviews_decision", type_="check")
        batch_op.create_check_constraint(
            "ck_savings_cash_reviews_stage",
            "stage IN ('cashier', 'accountant', 'manager')",
        )
        batch_op.create_check_constraint(
            "ck_savings_cash_reviews_decision",
            "decision IN ('received', 'not_received', 'approved', "
            "'not_approved', 'rejected')",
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
