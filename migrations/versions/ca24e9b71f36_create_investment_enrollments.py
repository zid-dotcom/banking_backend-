"""create cash investment enrollment workflow

Revision ID: ca24e9b71f36
Revises: c2f7419d0b6a
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "ca24e9b71f36"
down_revision: Union[str, Sequence[str], None] = "c2f7419d0b6a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "investment_enrollments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_code", sa.String(length=50), nullable=False),
        sa.Column("member_application_id", sa.Integer(), nullable=False),
        sa.Column("scheme_id", sa.Integer(), nullable=False),
        sa.Column("payment_frequency", sa.String(length=10), nullable=False),
        sa.Column("installment_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("payment_method", sa.String(length=20), nullable=False),
        sa.Column("branch_office_id", sa.Integer(), nullable=False),
        sa.Column("submitted_by", sa.Integer(), nullable=False),
        sa.Column(
            "application_status",
            sa.String(length=20),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["member_application_id"],
            ["member_applications.id"],
            name="fk_investment_enrollments_member",
        ),
        sa.ForeignKeyConstraint(
            ["scheme_id"],
            ["investment_schemes.id"],
            name="fk_investment_enrollments_scheme",
        ),
        sa.ForeignKeyConstraint(
            ["branch_office_id"],
            ["offices.id"],
            name="fk_investment_enrollments_branch",
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by"],
            ["users.id"],
            name="fk_investment_enrollments_submitter",
        ),
        sa.UniqueConstraint(
            "application_code",
            name="uq_investment_enrollments_application_code",
        ),
        sa.CheckConstraint(
            "payment_frequency IN ('daily', 'weekly', 'monthly')",
            name="ck_investment_enrollments_frequency",
        ),
        sa.CheckConstraint(
            "installment_amount > 0",
            name="ck_investment_enrollments_installment_amount",
        ),
        sa.CheckConstraint(
            "payment_method = 'cash'",
            name="ck_investment_enrollments_payment_method",
        ),
        sa.CheckConstraint(
            "application_status IN ('pending', 'approved', 'rejected')",
            name="ck_investment_enrollments_status",
        ),
    )
    op.create_index(
        "ix_investment_enrollments_branch_status",
        "investment_enrollments",
        ["branch_office_id", "application_status"],
    )

    op.create_table(
        "investment_enrollment_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enrollment_id", sa.Integer(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["investment_enrollments.id"],
            name="fk_investment_enrollment_reviews_enrollment",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
            name="fk_investment_enrollment_reviews_reviewer",
        ),
        sa.CheckConstraint(
            "stage IN ('cashier', 'accountant', 'manager')",
            name="ck_investment_enrollment_reviews_stage",
        ),
        sa.CheckConstraint(
            "decision IN ('received', 'not_received', 'approved', "
            "'not_approved', 'rejected')",
            name="ck_investment_enrollment_reviews_decision",
        ),
    )
    op.create_index(
        "ix_investment_enrollment_reviews_enrollment_id",
        "investment_enrollment_reviews",
        ["enrollment_id", "id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_investment_enrollment_reviews_enrollment_id",
        table_name="investment_enrollment_reviews",
    )
    op.drop_table("investment_enrollment_reviews")
    op.drop_index(
        "ix_investment_enrollments_branch_status",
        table_name="investment_enrollments",
    )
    op.drop_table("investment_enrollments")
