"""Create Fixed Deposit accounts when applications are approved.

Revision ID: c0d8e2f17a64
Revises: f4b7c1d9a630
Create Date: 2026-12-21
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c0d8e2f17a64"
down_revision: Union[str, Sequence[str], None] = "f4b7c1d9a630"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "fixed_deposit_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_number", sa.String(length=16), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("member_application_id", sa.Integer(), nullable=False),
        sa.Column("scheme_id", sa.Integer(), nullable=False),
        sa.Column("branch_office_id", sa.Integer(), nullable=False),
        sa.Column("principal_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column(
            "auto_renewal_requested",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("opened_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "opened_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "principal_amount > 0",
            name="ck_fixed_deposit_accounts_principal_positive",
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["fixed_deposit_account_applications.id"],
            name="fk_fixed_deposit_accounts_application_id",
        ),
        sa.ForeignKeyConstraint(
            ["member_application_id"],
            ["member_applications.id"],
            name="fk_fixed_deposit_accounts_member_application_id",
        ),
        sa.ForeignKeyConstraint(
            ["scheme_id"],
            ["deposit_schemes.id"],
            name="fk_fixed_deposit_accounts_scheme_id",
        ),
        sa.ForeignKeyConstraint(
            ["branch_office_id"],
            ["offices.id"],
            name="fk_fixed_deposit_accounts_branch_office_id",
        ),
        sa.ForeignKeyConstraint(
            ["opened_by_user_id"],
            ["users.id"],
            name="fk_fixed_deposit_accounts_opened_by_user_id",
        ),
        sa.UniqueConstraint(
            "account_number",
            name="uq_fixed_deposit_accounts_account_number",
        ),
        sa.UniqueConstraint(
            "application_id",
            name="uq_fixed_deposit_accounts_application_id",
        ),
    )


def downgrade() -> None:
    bind = op.get_bind()
    account_count = bind.execute(
        sa.text("SELECT count(*) FROM fixed_deposit_accounts")
    ).scalar_one()
    if account_count:
        raise RuntimeError(
            "Cannot downgrade while Fixed Deposit accounts exist"
        )
    op.drop_table("fixed_deposit_accounts")
