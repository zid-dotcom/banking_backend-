"""add stable numeric account codes to district and branch offices

Revision ID: ce4a92b1d730
Revises: b72e1c4f9a30
Create Date: 2026-12-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "ce4a92b1d730"
down_revision: Union[str, Sequence[str], None] = "b72e1c4f9a30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "offices",
        sa.Column("account_number_code", sa.String(length=3), nullable=True),
    )

    bind = op.get_bind()
    offices = sa.table(
        "offices",
        sa.column("id", sa.Integer()),
        sa.column("office_type", sa.String(length=30)),
        sa.column("district_id", sa.Integer()),
        sa.column("account_number_code", sa.String(length=3)),
    )
    district_rows = bind.execute(
        sa.select(offices.c.id)
        .where(offices.c.office_type == "district")
        .order_by(offices.c.id)
    ).all()
    if len(district_rows) > 999:
        raise RuntimeError("Cannot assign three-digit account codes to more than 999 districts")

    district_ids = set()
    for sequence, (office_id,) in enumerate(district_rows, start=1):
        district_ids.add(office_id)
        bind.execute(
            offices.update()
            .where(offices.c.id == office_id)
            .values(account_number_code=f"{sequence:03d}")
        )

    branch_rows = bind.execute(
        sa.select(offices.c.id, offices.c.district_id)
        .where(offices.c.office_type == "branch")
        .order_by(offices.c.district_id, offices.c.id)
    ).all()
    branch_sequences = {}
    for office_id, district_id in branch_rows:
        if district_id not in district_ids:
            raise RuntimeError(
                f"Branch office {office_id} has no valid district; fix its hierarchy before migrating"
            )
        sequence = branch_sequences.get(district_id, 0) + 1
        if sequence > 999:
            raise RuntimeError(
                f"District office {district_id} has more than 999 branches"
            )
        branch_sequences[district_id] = sequence
        bind.execute(
            offices.update()
            .where(offices.c.id == office_id)
            .values(account_number_code=f"{sequence:03d}")
        )

    op.create_index(
        "uq_offices_district_account_number_code",
        "offices",
        ["account_number_code"],
        unique=True,
        postgresql_where=sa.text(
            "office_type = 'district' AND account_number_code IS NOT NULL"
        ),
        sqlite_where=sa.text(
            "office_type = 'district' AND account_number_code IS NOT NULL"
        ),
    )
    op.create_index(
        "uq_offices_branch_district_account_number_code",
        "offices",
        ["district_id", "account_number_code"],
        unique=True,
        postgresql_where=sa.text(
            "office_type = 'branch' AND account_number_code IS NOT NULL"
        ),
        sqlite_where=sa.text(
            "office_type = 'branch' AND account_number_code IS NOT NULL"
        ),
    )

def downgrade() -> None:
    op.drop_index("uq_offices_branch_district_account_number_code", table_name="offices")
    op.drop_index("uq_offices_district_account_number_code", table_name="offices")
    op.drop_column("offices", "account_number_code")
