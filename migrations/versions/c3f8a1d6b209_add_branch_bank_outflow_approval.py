"""Add approval workflow to branch bank outflows.

Revision ID: c3f8a1d6b209
Revises: a64e9c2f71d8
Create Date: 2026-12-21
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3f8a1d6b209"
down_revision: Union[str, Sequence[str], None] = "a64e9c2f71d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("branch_bank_outflows") as batch_op:
        batch_op.add_column(
            sa.Column(
                "status",
                sa.String(length=20),
                nullable=False,
                server_default="pending",
            )
        )
        batch_op.add_column(sa.Column("reviewed_by_user_id", sa.Integer()))
        batch_op.add_column(sa.Column("reviewed_at", sa.DateTime()))
        batch_op.add_column(sa.Column("review_note", sa.Text()))
        batch_op.create_foreign_key(
            "fk_branch_bank_outflows_reviewed_by_user_id_users",
            "users",
            ["reviewed_by_user_id"],
            ["id"],
        )
        batch_op.create_check_constraint(
            "ck_branch_bank_outflows_status",
            "status IN ('pending', 'approved', 'rejected')",
        )

    op.execute(
        sa.text(
            "UPDATE branch_bank_outflows SET status = 'approved' "
            "WHERE bank_transaction_id IS NOT NULL"
        )
    )


def downgrade() -> None:
    with op.batch_alter_table("branch_bank_outflows") as batch_op:
        batch_op.drop_constraint(
            "ck_branch_bank_outflows_status",
            type_="check",
        )
        batch_op.drop_constraint(
            "fk_branch_bank_outflows_reviewed_by_user_id_users",
            type_="foreignkey",
        )
        batch_op.drop_column("review_note")
        batch_op.drop_column("reviewed_at")
        batch_op.drop_column("reviewed_by_user_id")
        batch_op.drop_column("status")
