"""Distinguish investment enrollment receipts from later collections.

Revision ID: 2d9a7f3c1b65
Revises: b6d2e9107c4a
Create Date: 2026-12-15
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision: str = "2d9a7f3c1b65"
down_revision: Union[str, Sequence[str], None] = "b6d2e9107c4a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_TYPE_CHECK = (
    "transaction_type IN ('deposit', 'withdrawal', 'investment_payment', "
    "'investment_enrollment_payment', 'member_registration_payment', "
    "'share_purchase_payment', 'savings_opening_payment')"
)
_TARGET_CHECK = (
    "(transaction_type IN ('investment_payment', "
    "'investment_enrollment_payment') "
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
    "(transaction_type = 'share_purchase_payment' "
    "AND share_id IS NOT NULL AND investment_enrollment_id IS NULL "
    "AND savings_account_id IS NULL AND member_application_id IS NULL "
    "AND savings_application_id IS NULL) OR "
    "(transaction_type = 'savings_opening_payment' "
    "AND savings_application_id IS NOT NULL "
    "AND investment_enrollment_id IS NULL AND savings_account_id IS NULL "
    "AND member_application_id IS NULL AND share_id IS NULL)"
)


def upgrade() -> None:
    connection = op.get_bind()
    checks = {
        constraint["name"]: (constraint.get("sqltext") or "").lower()
        for constraint in inspect(connection).get_check_constraints(
            "branch_cash_transactions"
        )
        if constraint.get("name")
    }
    if "investment_enrollment_payment" in checks.get(
        "ck_branch_cash_transactions_type",
        "",
    ) and "investment_enrollment_payment" in checks.get(
        "ck_branch_cash_transactions_target",
        "",
    ):
        return

    with op.batch_alter_table("branch_cash_transactions") as batch_op:
        if "ck_branch_cash_transactions_type" in checks:
            batch_op.drop_constraint(
                "ck_branch_cash_transactions_type",
                type_="check",
            )
        if "ck_branch_cash_transactions_target" in checks:
            batch_op.drop_constraint(
                "ck_branch_cash_transactions_target",
                type_="check",
            )
        batch_op.create_check_constraint(
            "ck_branch_cash_transactions_type",
            _TYPE_CHECK,
        )
        batch_op.create_check_constraint(
            "ck_branch_cash_transactions_target",
            _TARGET_CHECK,
        )


def downgrade() -> None:
    """Keep the additional transaction type for already-recorded receipts."""
