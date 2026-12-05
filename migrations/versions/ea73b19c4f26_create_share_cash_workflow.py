"""create share cash workflow audit

Revision ID: ea73b19c4f26
Revises: d8421c7b9a31
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "ea73b19c4f26"
down_revision: Union[str, Sequence[str], None] = "d8421c7b9a31"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "share_workflow_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("share_id", sa.Integer(), nullable=False),
        sa.Column("stage", sa.String(length=30), nullable=False),
        sa.Column("decision", sa.String(length=30), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "reviewed_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["share_id"],
            ["shares.id"],
            name="fk_share_workflow_reviews_share",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
            name="fk_share_workflow_reviews_reviewer",
        ),
        sa.CheckConstraint(
            "stage IN ('submission', 'cashier', 'accountant', "
            "'branch_manager_forward', 'branch_manager')",
            name="ck_share_workflow_reviews_stage",
        ),
        sa.CheckConstraint(
            "decision IN ('submitted', 'received', 'not_received', 'credited', "
            "'not_credited', 'forwarded_to_manager', 'approved', 'rejected')",
            name="ck_share_workflow_reviews_decision",
        ),
    )
    op.create_index(
        "ix_share_workflow_reviews_share_id",
        "share_workflow_reviews",
        ["share_id", "id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_share_workflow_reviews_share_id",
        table_name="share_workflow_reviews",
    )
    op.drop_table("share_workflow_reviews")
