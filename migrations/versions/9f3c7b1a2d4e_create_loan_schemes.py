"""create loan schemes

Revision ID: 9f3c7b1a2d4e
Revises: 67bf2c9a104d
Create Date: 2026-12-01

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9f3c7b1a2d4e"
down_revision: Union[str, Sequence[str], None] = "67bf2c9a104d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("loan_schemes"):
        return
    op.create_table(
        "loan_schemes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("min_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("max_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("annual_interest_rate", sa.Numeric(6, 3), nullable=False),
        sa.Column("interest_method", sa.String(length=30), nullable=False),
        sa.Column("min_tenure_months", sa.Integer(), nullable=False),
        sa.Column("max_tenure_months", sa.Integer(), nullable=False),
        sa.Column("repayment_frequency", sa.String(length=20), nullable=False),
        sa.Column("processing_fee_type", sa.String(length=20), nullable=False),
        sa.Column("processing_fee_value", sa.Numeric(12, 2), nullable=False),
        sa.Column("guarantor_required", sa.Boolean(), nullable=False),
        sa.Column("collateral_required", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_loan_schemes_created_by_users",
        ),
        sa.UniqueConstraint("code", name="uq_loan_schemes_code"),
        sa.CheckConstraint("min_amount > 0", name="ck_loan_schemes_min_amount_positive"),
        sa.CheckConstraint("max_amount >= min_amount", name="ck_loan_schemes_amount_range"),
        sa.CheckConstraint(
            "annual_interest_rate >= 0 AND annual_interest_rate <= 100",
            name="ck_loan_schemes_interest_rate_range",
        ),
        sa.CheckConstraint(
            "interest_method IN ('flat', 'reducing_balance')",
            name="ck_loan_schemes_interest_method",
        ),
        sa.CheckConstraint(
            "repayment_frequency IN ('daily', 'weekly', 'monthly')",
            name="ck_loan_schemes_repayment_frequency",
        ),
        sa.CheckConstraint(
            "processing_fee_type IN ('none', 'fixed', 'percentage')",
            name="ck_loan_schemes_processing_fee_type",
        ),
        sa.CheckConstraint(
            "min_tenure_months >= 1 AND max_tenure_months >= min_tenure_months",
            name="ck_loan_schemes_tenure_range",
        ),
        sa.CheckConstraint(
            "processing_fee_value >= 0",
            name="ck_loan_schemes_processing_fee_nonnegative",
        ),
        sa.CheckConstraint(
            "processing_fee_type != 'none' OR processing_fee_value = 0",
            name="ck_loan_schemes_no_fee_value",
        ),
        sa.CheckConstraint(
            "processing_fee_type != 'percentage' OR processing_fee_value <= 100",
            name="ck_loan_schemes_percentage_fee_range",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_loan_schemes_status",
        ),
    )


def downgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("loan_schemes"):
        op.drop_table("loan_schemes")
