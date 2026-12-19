"""Extend fixed-deposit applications with renewal and nominee documents.

Revision ID: a64e9c2f71d8
Revises: f1a9c7d2e604
Create Date: 2026-12-19
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a64e9c2f71d8"
down_revision: Union[str, Sequence[str], None] = "f1a9c7d2e604"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("fixed_deposit_account_applications") as batch_op:
        batch_op.alter_column(
            "nominee_name",
            existing_type=sa.String(length=150),
            nullable=True,
        )
        batch_op.alter_column(
            "nominee_relationship",
            existing_type=sa.String(length=60),
            nullable=True,
        )
        batch_op.alter_column(
            "nominee_date_of_birth",
            existing_type=sa.Date(),
            nullable=True,
        )
        batch_op.add_column(sa.Column("nominee_aadhaar_front_key", sa.String(300)))
        batch_op.add_column(sa.Column("nominee_aadhaar_back_key", sa.String(300)))
        batch_op.add_column(sa.Column("nominee_pan_encrypted", sa.Text()))
        batch_op.add_column(sa.Column("nominee_pan_last4", sa.String(4)))
        batch_op.add_column(
            sa.Column(
                "auto_renewal_requested",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    incomplete_nominees = bind.execute(
        sa.text(
            "SELECT count(*) FROM fixed_deposit_account_applications "
            "WHERE nominee_name IS NULL "
            "OR nominee_relationship IS NULL "
            "OR nominee_date_of_birth IS NULL"
        )
    ).scalar_one()
    if incomplete_nominees:
        raise RuntimeError(
            "Cannot downgrade FD nominee fields while applications without nominees exist"
        )

    with op.batch_alter_table("fixed_deposit_account_applications") as batch_op:
        batch_op.drop_column("auto_renewal_requested")
        batch_op.drop_column("nominee_pan_last4")
        batch_op.drop_column("nominee_pan_encrypted")
        batch_op.drop_column("nominee_aadhaar_back_key")
        batch_op.drop_column("nominee_aadhaar_front_key")
        batch_op.alter_column(
            "nominee_date_of_birth",
            existing_type=sa.Date(),
            nullable=False,
        )
        batch_op.alter_column(
            "nominee_relationship",
            existing_type=sa.String(length=60),
            nullable=False,
        )
        batch_op.alter_column(
            "nominee_name",
            existing_type=sa.String(length=150),
            nullable=False,
        )
