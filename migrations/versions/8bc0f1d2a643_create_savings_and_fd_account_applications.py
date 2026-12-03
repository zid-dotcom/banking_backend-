"""create savings and fixed-deposit account applications

Revision ID: 8bc0f1d2a643
Revises: 6d31a8f4c902
Create Date: 2026-12-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8bc0f1d2a643"
down_revision: Union[str, Sequence[str], None] = "6d31a8f4c902"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "savings_account_applications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_code", sa.String(length=40), nullable=False),
        sa.Column("member_application_id", sa.Integer(), nullable=False),
        sa.Column("scheme_id", sa.Integer(), nullable=False),
        sa.Column("deposit_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("nominee_name", sa.String(length=150), nullable=False),
        sa.Column("nominee_relationship", sa.String(length=60), nullable=False),
        sa.Column("nominee_date_of_birth", sa.Date(), nullable=False),
        sa.Column("nominee_aadhaar_encrypted", sa.Text(), nullable=False),
        sa.Column("nominee_aadhaar_last4", sa.String(length=4), nullable=False),
        sa.Column("branch_office_id", sa.Integer(), nullable=False),
        sa.Column("submitted_by", sa.Integer(), nullable=False),
        sa.Column("application_status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["member_application_id"],
            ["member_applications.id"],
            name="fk_savings_account_applications_member",
        ),
        sa.ForeignKeyConstraint(
            ["scheme_id"],
            ["savings_schemes.id"],
            name="fk_savings_account_applications_scheme",
        ),
        sa.ForeignKeyConstraint(
            ["branch_office_id"],
            ["offices.id"],
            name="fk_savings_account_applications_branch",
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by"],
            ["users.id"],
            name="fk_savings_account_applications_submitter",
        ),
        sa.UniqueConstraint(
            "application_code",
            name="uq_savings_account_applications_code",
        ),
        sa.CheckConstraint(
            "application_status IN ('pending', 'approved', 'rejected')",
            name="ck_savings_account_applications_status",
        ),
        sa.CheckConstraint(
            "deposit_amount > 0",
            name="ck_savings_account_applications_deposit_amount",
        ),
    )
    op.create_table(
        "fixed_deposit_account_applications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_code", sa.String(length=40), nullable=False),
        sa.Column("member_application_id", sa.Integer(), nullable=False),
        sa.Column("scheme_id", sa.Integer(), nullable=False),
        sa.Column("deposit_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("nominee_name", sa.String(length=150), nullable=False),
        sa.Column("nominee_relationship", sa.String(length=60), nullable=False),
        sa.Column("nominee_date_of_birth", sa.Date(), nullable=False),
        sa.Column("nominee_aadhaar_encrypted", sa.Text(), nullable=False),
        sa.Column("nominee_aadhaar_last4", sa.String(length=4), nullable=False),
        sa.Column("branch_office_id", sa.Integer(), nullable=False),
        sa.Column("submitted_by", sa.Integer(), nullable=False),
        sa.Column("application_status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["member_application_id"],
            ["member_applications.id"],
            name="fk_fixed_deposit_account_applications_member",
        ),
        sa.ForeignKeyConstraint(
            ["scheme_id"],
            ["deposit_schemes.id"],
            name="fk_fixed_deposit_account_applications_scheme",
        ),
        sa.ForeignKeyConstraint(
            ["branch_office_id"],
            ["offices.id"],
            name="fk_fixed_deposit_account_applications_branch",
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by"],
            ["users.id"],
            name="fk_fixed_deposit_account_applications_submitter",
        ),
        sa.UniqueConstraint(
            "application_code",
            name="uq_fixed_deposit_account_applications_code",
        ),
        sa.CheckConstraint(
            "application_status IN ('pending', 'approved', 'rejected')",
            name="ck_fixed_deposit_account_applications_status",
        ),
        sa.CheckConstraint(
            "deposit_amount > 0",
            name="ck_fixed_deposit_account_applications_deposit_amount",
        ),
    )


def downgrade() -> None:
    op.drop_table("fixed_deposit_account_applications")
    op.drop_table("savings_account_applications")
