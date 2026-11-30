"""link users to employees

Revision ID: e664ec0d9b15
Revises: 
Create Date: 2026-11-28 14:25:25.935450

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e664ec0d9b15'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    user_columns = {column["name"] for column in inspector.get_columns("users")}

    if "employee_id" not in user_columns:
        op.add_column("users", sa.Column("employee_id", sa.Integer(), nullable=True))

    inspector = sa.inspect(connection)
    foreign_keys = inspector.get_foreign_keys("users")
    if not any(
        key["constrained_columns"] == ["employee_id"]
        and key["referred_table"] == "employees"
        for key in foreign_keys
    ):
        op.create_foreign_key(
            "fk_users_employee_id_employees",
            "users",
            "employees",
            ["employee_id"],
            ["id"],
        )

    inspector = sa.inspect(connection)
    unique_constraints = inspector.get_unique_constraints("users")
    unique_indexes = inspector.get_indexes("users")
    has_employee_unique = any(
        constraint["column_names"] == ["employee_id"]
        for constraint in unique_constraints
    ) or any(
        index["column_names"] == ["employee_id"] and index["unique"]
        for index in unique_indexes
    )
    if not has_employee_unique:
        op.create_unique_constraint(
            "uq_users_employee_id",
            "users",
            ["employee_id"],
        )


def downgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    for foreign_key in inspector.get_foreign_keys("users"):
        if (
            foreign_key["constrained_columns"] == ["employee_id"]
            and foreign_key["referred_table"] == "employees"
            and foreign_key["name"]
        ):
            op.drop_constraint(foreign_key["name"], "users", type_="foreignkey")

    inspector = sa.inspect(connection)
    for constraint in inspector.get_unique_constraints("users"):
        if constraint["column_names"] == ["employee_id"] and constraint["name"]:
            op.drop_constraint(constraint["name"], "users", type_="unique")
    inspector = sa.inspect(connection)
    for index in inspector.get_indexes("users"):
        if (
            index["column_names"] == ["employee_id"]
            and index["unique"]
            and index["name"]
            and not index.get("duplicates_constraint")
        ):
            op.drop_index(index["name"], table_name="users")

    columns = {column["name"] for column in sa.inspect(connection).get_columns("users")}
    if "employee_id" in columns:
        op.drop_column("users", "employee_id")
