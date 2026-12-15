"""Log Cashier receipts from member and product workflows in the daily ledger.

Revision ID: b6d2e9107c4a
Revises: f2c8a6d4e910
Create Date: 2026-12-16
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision: str = "b6d2e9107c4a"
down_revision: Union[str, Sequence[str], None] = "f2c8a6d4e910"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_TYPE_CHECK = (
    "transaction_type IN ('deposit', 'withdrawal', 'investment_payment', "
    "'member_registration_payment', 'share_purchase_payment', "
    "'savings_opening_payment')"
)
_TARGET_CHECK = (
    "(transaction_type = 'investment_payment' "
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
    inspector = inspect(connection)
    table = "branch_cash_transactions"
    columns = {column["name"]: column for column in inspector.get_columns(table)}
    checks = {
        constraint["name"]: constraint
        for constraint in inspector.get_check_constraints(table)
        if constraint.get("name")
    }

    with op.batch_alter_table(table) as batch_op:
        for column_name, target_table, fk_name in (
            (
                "member_application_id",
                "member_applications",
                "fk_branch_cash_transactions_member_application",
            ),
            ("share_id", "shares", "fk_branch_cash_transactions_share"),
            (
                "savings_application_id",
                "savings_account_applications",
                "fk_branch_cash_transactions_savings_application",
            ),
        ):
            if column_name not in columns:
                batch_op.add_column(sa.Column(column_name, sa.Integer(), nullable=True))
                batch_op.create_foreign_key(
                    fk_name,
                    target_table,
                    [column_name],
                    ["id"],
                )

        transaction_type = columns.get("transaction_type", {}).get("type")
        if transaction_type is not None and getattr(transaction_type, "length", 0) < 40:
            batch_op.alter_column(
                "transaction_type",
                existing_type=transaction_type,
                type_=sa.String(40),
                existing_nullable=False,
            )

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

    indexes = {
        index["name"]
        for index in inspect(connection).get_indexes(table)
        if index.get("name")
    }
    for index_name, column_name in (
        (
            "uq_branch_cash_transactions_member_application",
            "member_application_id",
        ),
        ("uq_branch_cash_transactions_share", "share_id"),
        (
            "uq_branch_cash_transactions_savings_application",
            "savings_application_id",
        ),
    ):
        if index_name not in indexes:
            op.create_index(
                index_name,
                table,
                [column_name],
                unique=True,
                sqlite_where=sa.text(f"{column_name} IS NOT NULL"),
                postgresql_where=sa.text(f"{column_name} IS NOT NULL"),
            )


def downgrade() -> None:
    """Keep ledger target columns and receipts so existing cash records remain valid."""
