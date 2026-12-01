"""create branch cost centres

Revision ID: 67bf2c9a104d
Revises: 89c24db132a1
Create Date: 2026-12-01

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "67bf2c9a104d"
down_revision: Union[str, Sequence[str], None] = "89c24db132a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not sa.inspect(op.get_bind()).has_table("cost_centres"):
        op.create_table(
            "cost_centres",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code", sa.String(length=20), nullable=False),
            sa.Column("name", sa.String(length=150), nullable=False),
            sa.Column("branch_office_id", sa.Integer(), nullable=True),
            sa.Column("locked_at", sa.DateTime(), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.ForeignKeyConstraint(
                ["branch_office_id"],
                ["offices.id"],
                name="fk_cost_centres_branch_office_id_offices",
            ),
            sa.ForeignKeyConstraint(
                ["created_by"],
                ["users.id"],
                name="fk_cost_centres_created_by_users",
            ),
            sa.UniqueConstraint("code", name="uq_cost_centres_code"),
            sa.UniqueConstraint(
                "branch_office_id",
                name="uq_cost_centres_branch_office_id",
            ),
        )


def downgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("cost_centres"):
        op.drop_table("cost_centres")
