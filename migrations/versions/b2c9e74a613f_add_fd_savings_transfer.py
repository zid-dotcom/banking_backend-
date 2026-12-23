"""Add Fixed Deposit funding from Savings accounts.

Revision ID: b2c9e74a613f
Revises: 7a1722348f4c
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b2c9e74a613f"
down_revision: Union[str, Sequence[str], None] = "7a1722348f4c"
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
            "('online', 'cash', 'savings_transfer')",
        )
        batch_op.add_column(
            sa.Column("source_savings_account_id", sa.Integer(), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_fixed_deposit_account_applications_source_savings_account",
            "savings_accounts",
            ["source_savings_account_id"],
            ["id"],
        )
        batch_op.create_check_constraint(
            "ck_fixed_deposit_account_applications_savings_source",
            "(payment_method = 'savings_transfer' "
            "AND source_savings_account_id IS NOT NULL) OR "
            "(payment_method != 'savings_transfer' "
            "AND source_savings_account_id IS NULL) OR "
            "(payment_method IS NULL AND source_savings_account_id IS NULL)",
        )

    op.create_table(
        "fixed_deposit_savings_transfers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("savings_account_id", sa.Integer(), nullable=False),
        sa.Column("fixed_deposit_account_id", sa.Integer(), nullable=False),
        sa.Column("member_application_id", sa.Integer(), nullable=False),
        sa.Column("branch_office_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("savings_balance_after", sa.Numeric(14, 2), nullable=False),
        sa.Column("approved_by_user_id", sa.Integer(), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("transfer_code", sa.String(40), nullable=False, unique=True),
        sa.UniqueConstraint(
            "application_id",
            name="uq_fixed_deposit_savings_transfers_application",
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["fixed_deposit_account_applications.id"],
            name="fk_fixed_deposit_savings_transfers_application",
        ),
        sa.ForeignKeyConstraint(
            ["savings_account_id"],
            ["savings_accounts.id"],
            name="fk_fixed_deposit_savings_transfers_savings_account",
        ),
        sa.ForeignKeyConstraint(
            ["fixed_deposit_account_id"],
            ["fixed_deposit_accounts.id"],
            name="fk_fixed_deposit_savings_transfers_fixed_deposit_account",
        ),
        sa.ForeignKeyConstraint(
            ["member_application_id"],
            ["member_applications.id"],
            name="fk_fixed_deposit_savings_transfers_member",
        ),
        sa.ForeignKeyConstraint(
            ["branch_office_id"],
            ["offices.id"],
            name="fk_fixed_deposit_savings_transfers_branch",
        ),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
            name="fk_fixed_deposit_savings_transfers_approved_by",
        ),
        sa.CheckConstraint("amount > 0", name="ck_fixed_deposit_savings_transfer_amount"),
        sa.CheckConstraint(
            "savings_balance_after >= 0",
            name="ck_fixed_deposit_savings_transfer_balance",
        ),
    )
    op.create_index(
        "ix_fixed_deposit_savings_transfers_branch_date",
        "fixed_deposit_savings_transfers",
        ["branch_office_id", "business_date", "id"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    transfer_count = bind.exec_driver_sql(
        "SELECT count(*) FROM fixed_deposit_savings_transfers"
    ).scalar_one()
    if transfer_count:
        raise RuntimeError(
            "Cannot downgrade while Savings-to-FD transfer records exist"
        )
    op.drop_index(
        "ix_fixed_deposit_savings_transfers_branch_date",
        table_name="fixed_deposit_savings_transfers",
    )
    op.drop_table("fixed_deposit_savings_transfers")
    with op.batch_alter_table("fixed_deposit_account_applications") as batch_op:
        batch_op.drop_constraint(
            "ck_fixed_deposit_account_applications_savings_source",
            type_="check",
        )
        batch_op.drop_constraint(
            "fk_fixed_deposit_account_applications_source_savings_account",
            type_="foreignkey",
        )
        batch_op.drop_column("source_savings_account_id")
        batch_op.drop_constraint(
            "ck_fixed_deposit_account_applications_payment_method",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_fixed_deposit_account_applications_payment_method",
            "payment_method IS NULL OR payment_method IN ('online', 'cash')",
        )
