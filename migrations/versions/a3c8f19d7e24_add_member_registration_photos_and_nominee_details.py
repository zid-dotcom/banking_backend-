"""Add member registration photos and nominee details.

Revision ID: a3c8f19d7e24
Revises: 91d4a7b2c603
Create Date: 2026-12-17
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a3c8f19d7e24"
down_revision: Union[str, Sequence[str], None] = "91d4a7b2c603"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("member_applications") as batch_op:
        batch_op.add_column(sa.Column("member_photo_key", sa.String(length=300)))
        batch_op.add_column(sa.Column("member_signature_key", sa.String(length=300)))
        batch_op.add_column(sa.Column("nominee_date_of_birth", sa.Date()))
        batch_op.add_column(sa.Column("nominee_aadhaar_encrypted", sa.Text()))
        batch_op.add_column(sa.Column("nominee_aadhaar_last4", sa.String(length=4)))
        batch_op.add_column(
            sa.Column("nominee_aadhaar_front_key", sa.String(length=300))
        )
        batch_op.add_column(
            sa.Column("nominee_aadhaar_back_key", sa.String(length=300))
        )
        batch_op.add_column(sa.Column("nominee_pan_encrypted", sa.Text()))
        batch_op.add_column(sa.Column("nominee_pan_last4", sa.String(length=4)))


def downgrade() -> None:
    with op.batch_alter_table("member_applications") as batch_op:
        batch_op.drop_column("nominee_pan_last4")
        batch_op.drop_column("nominee_pan_encrypted")
        batch_op.drop_column("nominee_aadhaar_back_key")
        batch_op.drop_column("nominee_aadhaar_front_key")
        batch_op.drop_column("nominee_aadhaar_last4")
        batch_op.drop_column("nominee_aadhaar_encrypted")
        batch_op.drop_column("nominee_date_of_birth")
        batch_op.drop_column("member_signature_key")
        batch_op.drop_column("member_photo_key")
