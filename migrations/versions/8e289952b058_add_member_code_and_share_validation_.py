
"""Update shares with member application reference

Revision ID: 8e289952b058
Revises: c67e3f12a904
"""

from alembic import op
import sqlalchemy as sa


revision = "8e289952b058"
down_revision = "c67e3f12a904"
branch_labels = None
depends_on = None


def upgrade() -> None:

    # 1. Add member_application_id
    op.add_column(
        "shares",
        sa.Column(
            "member_application_id",
            sa.Integer(),
            nullable=False,
        ),
    )

    # 2. Add member_code
    op.add_column(
        "shares",
        sa.Column(
            "member_code",
            sa.String(length=40),
            nullable=False,
        ),
    )

    # 3. Add foreign key to member_applications
    op.create_foreign_key(
        "fk_shares_member_application_id",
        "shares",
        "member_applications",
        ["member_application_id"],
        ["id"],
    )

    # 4. Add member indexes
    op.create_index(
        "ix_shares_member_application_id",
        "shares",
        ["member_application_id"],
        unique=False,
    )

    op.create_index(
        "ix_shares_member_code",
        "shares",
        ["member_code"],
        unique=False,
    )

    # 5. Add validation constraints
    op.create_check_constraint(
        "check_number_of_shares_positive",
        "shares",
        "number_of_shares > 0",
    )

    op.create_check_constraint(
        "check_share_amount_positive",
        "shares",
        "share_amount > 0 AND total_amount > 0",
    )

    # 6. Remove old member user_id column
    op.drop_column("shares", "user_id")


def downgrade() -> None:

    # Restore old user_id column
    op.add_column(
        "shares",
        sa.Column(
            "user_id",
            sa.Integer(),
            nullable=True,
        ),
    )

    # Remove validation constraints
    op.drop_constraint(
        "check_share_amount_positive",
        "shares",
        type_="check",
    )

    op.drop_constraint(
        "check_number_of_shares_positive",
        "shares",
        type_="check",
    )

    # Remove indexes
    op.drop_index(
        "ix_shares_member_code",
        table_name="shares",
    )

    op.drop_index(
        "ix_shares_member_application_id",
        table_name="shares",
    )

    # Remove foreign key
    op.drop_constraint(
        "fk_shares_member_application_id",
        "shares",
        type_="foreignkey",
    )

    # Remove member columns
    op.drop_column("shares", "member_code")
    op.drop_column("shares", "member_application_id")
