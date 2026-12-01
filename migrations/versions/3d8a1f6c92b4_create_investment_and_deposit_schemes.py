"""create recurring investment and fixed-deposit schemes

Revision ID: 3d8a1f6c92b4
Revises: 9f3c7b1a2d4e
Create Date: 2026-12-01

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3d8a1f6c92b4"
down_revision: Union[str, Sequence[str], None] = "9f3c7b1a2d4e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _create_investment_schemes() -> None:
    if sa.inspect(op.get_bind()).has_table("investment_schemes"):
        return
    op.create_table(
        "investment_schemes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("daily_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("weekly_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("monthly_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("term_months", sa.Integer(), nullable=False),
        sa.Column("annual_interest_rate", sa.Numeric(6, 3), nullable=False),
        sa.Column("interest_method", sa.String(length=30), nullable=False),
        sa.Column("early_withdrawal_allowed", sa.Boolean(), nullable=False),
        sa.Column("early_withdrawal_penalty_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_investment_schemes_created_by_users",
        ),
        sa.UniqueConstraint("code", name="uq_investment_schemes_code"),
        sa.CheckConstraint("daily_amount > 0", name="ck_investment_schemes_daily_amount"),
        sa.CheckConstraint("weekly_amount > 0", name="ck_investment_schemes_weekly_amount"),
        sa.CheckConstraint("monthly_amount > 0", name="ck_investment_schemes_monthly_amount"),
        sa.CheckConstraint(
            "term_months >= 1 AND term_months <= 600",
            name="ck_investment_schemes_term",
        ),
        sa.CheckConstraint(
            "annual_interest_rate >= 0 AND annual_interest_rate <= 100",
            name="ck_investment_schemes_interest_rate",
        ),
        sa.CheckConstraint(
            "interest_method IN ('simple', 'compound_monthly')",
            name="ck_investment_schemes_interest_method",
        ),
        sa.CheckConstraint(
            "early_withdrawal_penalty_percent >= 0 AND early_withdrawal_penalty_percent <= 100",
            name="ck_investment_schemes_early_penalty",
        ),
        sa.CheckConstraint(
            "early_withdrawal_allowed OR early_withdrawal_penalty_percent = 0",
            name="ck_investment_schemes_no_early_penalty",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_investment_schemes_status",
        ),
    )


def _create_deposit_schemes() -> None:
    if sa.inspect(op.get_bind()).has_table("deposit_schemes"):
        return
    op.create_table(
        "deposit_schemes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("min_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("max_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("term_months", sa.Integer(), nullable=False),
        sa.Column("annual_interest_rate", sa.Numeric(6, 3), nullable=False),
        sa.Column("interest_method", sa.String(length=30), nullable=False),
        sa.Column("early_withdrawal_allowed", sa.Boolean(), nullable=False),
        sa.Column("early_withdrawal_penalty_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_deposit_schemes_created_by_users",
        ),
        sa.UniqueConstraint("code", name="uq_deposit_schemes_code"),
        sa.CheckConstraint("min_amount > 0", name="ck_deposit_schemes_min_amount"),
        sa.CheckConstraint("max_amount >= min_amount", name="ck_deposit_schemes_amount_range"),
        sa.CheckConstraint(
            "term_months >= 1 AND term_months <= 600",
            name="ck_deposit_schemes_term",
        ),
        sa.CheckConstraint(
            "annual_interest_rate >= 0 AND annual_interest_rate <= 100",
            name="ck_deposit_schemes_interest_rate",
        ),
        sa.CheckConstraint(
            "interest_method IN ('simple', 'compound_monthly')",
            name="ck_deposit_schemes_interest_method",
        ),
        sa.CheckConstraint(
            "early_withdrawal_penalty_percent >= 0 AND early_withdrawal_penalty_percent <= 100",
            name="ck_deposit_schemes_early_penalty",
        ),
        sa.CheckConstraint(
            "early_withdrawal_allowed OR early_withdrawal_penalty_percent = 0",
            name="ck_deposit_schemes_no_early_penalty",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_deposit_schemes_status",
        ),
    )


def upgrade() -> None:
    _create_investment_schemes()
    _create_deposit_schemes()


def downgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("deposit_schemes"):
        op.drop_table("deposit_schemes")
    if sa.inspect(op.get_bind()).has_table("investment_schemes"):
        op.drop_table("investment_schemes")
