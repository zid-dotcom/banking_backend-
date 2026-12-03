"""add payment details to account applications

Revision ID: 91d7a4c26e10
Revises: 8bc0f1d2a643
Create Date: 2026-12-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "91d7a4c26e10"
down_revision: Union[str, Sequence[str], None] = "8bc0f1d2a643"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_TABLES = (
    "savings_account_applications",
    "fixed_deposit_account_applications",
)


def upgrade() -> None:
    for table in _TABLES:
        with op.batch_alter_table(table) as batch_op:
            batch_op.add_column(sa.Column("payment_method", sa.String(length=20), nullable=True))
            batch_op.add_column(
                sa.Column("payment_transaction_id", sa.String(length=120), nullable=True)
            )
            batch_op.add_column(
                sa.Column("payment_proof_key", sa.String(length=300), nullable=True)
            )
            batch_op.alter_column(
                "nominee_aadhaar_encrypted",
                existing_type=sa.Text(),
                nullable=True,
            )
            batch_op.alter_column(
                "nominee_aadhaar_last4",
                existing_type=sa.String(length=4),
                nullable=True,
            )
            batch_op.create_check_constraint(
                f"ck_{table}_payment_method",
                "payment_method IS NULL OR payment_method IN ('online', 'cash')",
            )


def downgrade() -> None:
    connection = op.get_bind()
    for table in _TABLES:
        has_missing_aadhaar = connection.execute(
            sa.text(
                f"SELECT 1 FROM {table} "
                "WHERE nominee_aadhaar_encrypted IS NULL "
                "OR nominee_aadhaar_last4 IS NULL LIMIT 1"
            )
        ).first()
        if has_missing_aadhaar:
            raise RuntimeError(
                f"Cannot downgrade {table}: some applications have no nominee Aadhaar"
            )
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_constraint(
                f"ck_{table}_payment_method",
                type_="check",
            )
            batch_op.drop_column("payment_proof_key")
            batch_op.drop_column("payment_transaction_id")
            batch_op.drop_column("payment_method")
            batch_op.alter_column(
                "nominee_aadhaar_encrypted",
                existing_type=sa.Text(),
                nullable=False,
            )
            batch_op.alter_column(
                "nominee_aadhaar_last4",
                existing_type=sa.String(length=4),
                nullable=False,
            )
