"""create member applications

Revision ID: 71c4a8d9f203
Revises: 5b91e4c7a20d
Create Date: 2026-12-01

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "71c4a8d9f203"
down_revision: Union[str, Sequence[str], None] = "5b91e4c7a20d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("member_applications"):
        return
    op.create_table(
        "member_applications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_code", sa.String(length=40), nullable=False),
        sa.Column("member_code", sa.String(length=40), nullable=True),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("aadhaar_encrypted", sa.Text(), nullable=False),
        sa.Column("aadhaar_last4", sa.String(length=4), nullable=False),
        sa.Column("aadhaar_lookup_hash", sa.String(length=64), nullable=False),
        sa.Column("aadhaar_front_key", sa.String(length=300), nullable=False),
        sa.Column("aadhaar_back_key", sa.String(length=300), nullable=False),
        sa.Column("pan_encrypted", sa.Text(), nullable=True),
        sa.Column("nominee_name", sa.String(length=150), nullable=True),
        sa.Column("nominee_relationship", sa.String(length=60), nullable=True),
        sa.Column("nominee_phone", sa.String(length=20), nullable=True),
        sa.Column("payment_transaction_id", sa.String(length=120), nullable=False),
        sa.Column("payment_proof_key", sa.String(length=300), nullable=False),
        sa.Column("membership_fee", sa.Numeric(12, 2), nullable=False),
        sa.Column("payment_status", sa.String(length=30), nullable=False),
        sa.Column("application_status", sa.String(length=30), nullable=False),
        sa.Column("branch_office_id", sa.Integer(), nullable=False),
        sa.Column("submitted_by", sa.Integer(), nullable=False),
        sa.Column("payment_reviewed_by", sa.Integer(), nullable=True),
        sa.Column("payment_reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("payment_review_note", sa.Text(), nullable=True),
        sa.Column("approved_by", sa.Integer(), nullable=True),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["branch_office_id"],
            ["offices.id"],
            name="fk_member_applications_branch_office_id_offices",
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by"],
            ["users.id"],
            name="fk_member_applications_submitted_by_users",
        ),
        sa.ForeignKeyConstraint(
            ["payment_reviewed_by"],
            ["users.id"],
            name="fk_member_applications_payment_reviewed_by_users",
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.id"],
            name="fk_member_applications_approved_by_users",
        ),
        sa.UniqueConstraint(
            "application_code",
            name="uq_member_applications_code",
        ),
        sa.UniqueConstraint(
            "member_code",
            name="uq_member_applications_member_code",
        ),
        sa.UniqueConstraint(
            "aadhaar_lookup_hash",
            name="uq_member_applications_aadhaar_hash",
        ),
        sa.UniqueConstraint(
            "payment_transaction_id",
            name="uq_member_applications_payment_transaction_id",
        ),
        sa.CheckConstraint(
            "payment_status IN ('pending_verification', 'credited', 'rejected')",
            name="ck_member_applications_payment_status",
        ),
        sa.CheckConstraint(
            "application_status IN ('payment_pending', 'approval_pending', 'approved', 'rejected')",
            name="ck_member_applications_application_status",
        ),
    )


def downgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("member_applications"):
        op.drop_table("member_applications")
