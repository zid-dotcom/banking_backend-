"""Support initial shares created with member registration.

Revision ID: d8421c7b9a31
Revises: ca9c025da619
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d8421c7b9a31"
down_revision: Union[str, Sequence[str], None] = "ca9c025da619"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("shares") as batch_op:
        batch_op.alter_column(
            "member_code",
            existing_type=sa.String(length=40),
            nullable=True,
        )
        batch_op.alter_column(
            "transaction_id",
            existing_type=sa.String(length=100),
            type_=sa.String(length=120),
            existing_nullable=True,
        )
        batch_op.add_column(
            sa.Column(
                "source_type",
                sa.String(length=20),
                server_default="purchase",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column("cashier_reviewed_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "district_accountant_verified_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column("branch_accountant_forwarded_by", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "branch_accountant_forwarded_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )
        batch_op.create_foreign_key(
            "fk_shares_branch_accountant_forwarded_by_users",
            "users",
            ["branch_accountant_forwarded_by"],
            ["id"],
        )
        batch_op.create_check_constraint(
            "check_share_source_type",
            "source_type IN ('registration', 'purchase')",
        )

    op.create_index(
        "uq_shares_registration_application",
        "shares",
        ["member_application_id"],
        unique=True,
        sqlite_where=sa.text("source_type = 'registration'"),
        postgresql_where=sa.text("source_type = 'registration'"),
    )


def downgrade() -> None:
    connection = op.get_bind()
    registration_share_count = connection.execute(
        sa.text("SELECT COUNT(*) FROM shares WHERE source_type = 'registration'")
    ).scalar_one()
    if registration_share_count:
        raise RuntimeError(
            "Cannot downgrade while initial registration share records exist"
        )

    op.drop_index("uq_shares_registration_application", table_name="shares")
    with op.batch_alter_table("shares") as batch_op:
        batch_op.drop_constraint("check_share_source_type", type_="check")
        batch_op.drop_constraint(
            "fk_shares_branch_accountant_forwarded_by_users",
            type_="foreignkey",
        )
        batch_op.drop_column("branch_accountant_forwarded_at")
        batch_op.drop_column("branch_accountant_forwarded_by")
        batch_op.drop_column("district_accountant_verified_at")
        batch_op.drop_column("cashier_reviewed_at")
        batch_op.drop_column("source_type")
        batch_op.alter_column(
            "member_code",
            existing_type=sa.String(length=40),
            nullable=False,
        )
        batch_op.alter_column(
            "transaction_id",
            existing_type=sa.String(length=120),
            type_=sa.String(length=100),
            existing_nullable=True,
        )
