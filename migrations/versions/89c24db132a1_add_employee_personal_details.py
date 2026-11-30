"""add employee address and Aadhaar last four digits

Revision ID: 89c24db132a1
Revises: e664ec0d9b15
Create Date: 2026-11-30

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "89c24db132a1"
down_revision: Union[str, Sequence[str], None] = "e664ec0d9b15"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("employees")}
    if "address" not in columns:
        op.add_column("employees", sa.Column("address", sa.String(length=500), nullable=True))
    if "aadhaar_last4" not in columns:
        op.add_column("employees", sa.Column("aadhaar_last4", sa.String(length=4), nullable=True))


def downgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("employees")}
    if "aadhaar_last4" in columns:
        op.drop_column("employees", "aadhaar_last4")
    if "address" in columns:
        op.drop_column("employees", "address")
