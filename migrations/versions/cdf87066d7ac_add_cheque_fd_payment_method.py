"""add cheque fd payment method

Revision ID: cdf87066d7ac
Revises: fc8463ee194e
Create Date: 2026-12-31 15:21:48.702139

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cdf87066d7ac'
down_revision: Union[str, Sequence[str], None] = 'fc8463ee194e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("fixed_deposit_account_applications") as batch_op:
        batch_op.drop_constraint(
            "ck_fixed_deposit_account_applications_payment_method",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_fixed_deposit_account_applications_payment_method",
            "payment_method IS NULL OR payment_method IN "
            "('online', 'cash', 'savings_transfer', 'cheque')",
        )


def downgrade() -> None:
    bind = op.get_bind()
    cheque_applications = bind.exec_driver_sql(
        "SELECT count(*) FROM fixed_deposit_account_applications "
        "WHERE payment_method = 'cheque'"
    ).scalar_one()
    if cheque_applications:
        raise RuntimeError(
            "Cannot remove cheque payment support while cheque FD applications exist"
        )

    with op.batch_alter_table("fixed_deposit_account_applications") as batch_op:
        batch_op.drop_constraint(
            "ck_fixed_deposit_account_applications_payment_method",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_fixed_deposit_account_applications_payment_method",
            "payment_method IS NULL OR payment_method IN "
            "('online', 'cash', 'savings_transfer')",
        )
