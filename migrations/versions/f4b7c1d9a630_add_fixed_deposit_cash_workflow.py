"""Add staged cash workflow for Fixed Deposit applications.

Revision ID: f4b7c1d9a630
Revises: e2a4b91c7d60
Create Date: 2026-12-21
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f4b7c1d9a630"
down_revision: Union[str, Sequence[str], None] = "e2a4b91c7d60"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_TRANSACTION_TYPE_CONSTRAINT = (
    "transaction_type IN ('deposit', 'withdrawal', 'investment_payment', "
    "'investment_enrollment_payment', 'member_registration_payment', "
    "'share_purchase_payment', 'savings_opening_payment', "
    "'fixed_deposit_payment')"
)

_TRANSACTION_TARGET_CONSTRAINT = (
    "(transaction_type IN ('investment_payment', 'investment_enrollment_payment') "
    "AND investment_enrollment_id IS NOT NULL AND savings_account_id IS NULL "
    "AND member_application_id IS NULL AND share_id IS NULL "
    "AND savings_application_id IS NULL AND fixed_deposit_application_id IS NULL) OR "
    "(transaction_type IN ('deposit', 'withdrawal') "
    "AND savings_account_id IS NOT NULL AND investment_enrollment_id IS NULL "
    "AND member_application_id IS NULL AND share_id IS NULL "
    "AND savings_application_id IS NULL AND fixed_deposit_application_id IS NULL) OR "
    "(transaction_type = 'member_registration_payment' "
    "AND member_application_id IS NOT NULL AND investment_enrollment_id IS NULL "
    "AND savings_account_id IS NULL AND share_id IS NULL "
    "AND savings_application_id IS NULL AND fixed_deposit_application_id IS NULL) OR "
    "(transaction_type = 'share_purchase_payment' AND share_id IS NOT NULL "
    "AND investment_enrollment_id IS NULL AND savings_account_id IS NULL "
    "AND member_application_id IS NULL AND savings_application_id IS NULL "
    "AND fixed_deposit_application_id IS NULL) OR "
    "(transaction_type = 'savings_opening_payment' "
    "AND savings_application_id IS NOT NULL AND investment_enrollment_id IS NULL "
    "AND savings_account_id IS NULL AND member_application_id IS NULL "
    "AND share_id IS NULL AND fixed_deposit_application_id IS NULL) OR "
    "(transaction_type = 'fixed_deposit_payment' "
    "AND fixed_deposit_application_id IS NOT NULL "
    "AND investment_enrollment_id IS NULL AND savings_account_id IS NULL "
    "AND member_application_id IS NULL AND share_id IS NULL "
    "AND savings_application_id IS NULL)"
)

_PREVIOUS_TRANSACTION_TARGET_CONSTRAINT = (
    "(transaction_type IN ('investment_payment', 'investment_enrollment_payment') "
    "AND investment_enrollment_id IS NOT NULL AND savings_account_id IS NULL "
    "AND member_application_id IS NULL AND share_id IS NULL "
    "AND savings_application_id IS NULL) OR "
    "(transaction_type IN ('deposit', 'withdrawal') "
    "AND savings_account_id IS NOT NULL AND investment_enrollment_id IS NULL "
    "AND member_application_id IS NULL AND share_id IS NULL "
    "AND savings_application_id IS NULL) OR "
    "(transaction_type = 'member_registration_payment' "
    "AND member_application_id IS NOT NULL AND investment_enrollment_id IS NULL "
    "AND savings_account_id IS NULL AND share_id IS NULL "
    "AND savings_application_id IS NULL) OR "
    "(transaction_type = 'share_purchase_payment' AND share_id IS NOT NULL "
    "AND investment_enrollment_id IS NULL AND savings_account_id IS NULL "
    "AND member_application_id IS NULL AND savings_application_id IS NULL) OR "
    "(transaction_type = 'savings_opening_payment' "
    "AND savings_application_id IS NOT NULL AND investment_enrollment_id IS NULL "
    "AND savings_account_id IS NULL AND member_application_id IS NULL "
    "AND share_id IS NULL)"
)


def upgrade() -> None:
    op.create_table(
        "fixed_deposit_application_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("stage", sa.String(length=20), nullable=False),
        sa.Column("decision", sa.String(length=20), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "reviewed_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "stage IN ('cashier', 'accountant', 'manager')",
            name="ck_fixed_deposit_application_reviews_stage",
        ),
        sa.CheckConstraint(
            "decision IN ('received', 'not_received', 'approved', "
            "'not_approved', 'rejected')",
            name="ck_fixed_deposit_application_reviews_decision",
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["fixed_deposit_account_applications.id"],
            name="fk_fixed_deposit_application_reviews_application_id",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
            name="fk_fixed_deposit_application_reviews_reviewed_by_user_id",
        ),
    )
    op.create_index(
        "ix_fixed_deposit_application_reviews_application_id",
        "fixed_deposit_application_reviews",
        ["application_id", "id"],
    )

    with op.batch_alter_table("branch_cash_transactions") as batch_op:
        batch_op.drop_constraint(
            "ck_branch_cash_transactions_target",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_branch_cash_transactions_type",
            type_="check",
        )
        batch_op.add_column(
            sa.Column("fixed_deposit_application_id", sa.Integer(), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_branch_cash_transactions_fixed_deposit_application_id",
            "fixed_deposit_account_applications",
            ["fixed_deposit_application_id"],
            ["id"],
        )
        batch_op.create_check_constraint(
            "ck_branch_cash_transactions_type",
            _TRANSACTION_TYPE_CONSTRAINT,
        )
        batch_op.create_check_constraint(
            "ck_branch_cash_transactions_target",
            _TRANSACTION_TARGET_CONSTRAINT,
        )

    op.create_index(
        "uq_branch_cash_transactions_fixed_deposit_application",
        "branch_cash_transactions",
        ["fixed_deposit_application_id"],
        unique=True,
        postgresql_where=sa.text("fixed_deposit_application_id IS NOT NULL"),
        sqlite_where=sa.text("fixed_deposit_application_id IS NOT NULL"),
    )


def downgrade() -> None:
    bind = op.get_bind()
    fixed_deposit_transactions = bind.execute(
        sa.text(
            "SELECT count(*) FROM branch_cash_transactions "
            "WHERE transaction_type = 'fixed_deposit_payment'"
        )
    ).scalar_one()
    if fixed_deposit_transactions:
        raise RuntimeError(
            "Cannot downgrade while Fixed Deposit cash receipts exist"
        )
    op.drop_index(
        "uq_branch_cash_transactions_fixed_deposit_application",
        table_name="branch_cash_transactions",
    )
    with op.batch_alter_table("branch_cash_transactions") as batch_op:
        batch_op.drop_constraint(
            "ck_branch_cash_transactions_target",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_branch_cash_transactions_type",
            type_="check",
        )
        batch_op.drop_constraint(
            "fk_branch_cash_transactions_fixed_deposit_application_id",
            type_="foreignkey",
        )
        batch_op.drop_column("fixed_deposit_application_id")
        batch_op.create_check_constraint(
            "ck_branch_cash_transactions_type",
            "transaction_type IN ('deposit', 'withdrawal', 'investment_payment', "
            "'investment_enrollment_payment', 'member_registration_payment', "
            "'share_purchase_payment', 'savings_opening_payment')",
        )
        batch_op.create_check_constraint(
            "ck_branch_cash_transactions_target",
            _PREVIOUS_TRANSACTION_TARGET_CONSTRAINT,
        )
    op.drop_index(
        "ix_fixed_deposit_application_reviews_application_id",
        table_name="fixed_deposit_application_reviews",
    )
    op.drop_table("fixed_deposit_application_reviews")
