"""create share settings table

Revision ID: cfef62fe21a6
Revises: 91d7a4c26e10
Create Date: 2026-12-03 13:16:44.627858

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cfef62fe21a6'
down_revision: Union[str, Sequence[str], None] = '91d7a4c26e10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    op.create_table(
        'share_settings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('share_amount', sa.Numeric(12, 2), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=True
        ),
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=True
        ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(
        op.f('ix_share_settings_id'),
        'share_settings',
        ['id'],
        unique=False
    )


def downgrade():
    op.drop_index(
        op.f('ix_share_settings_id'),
        table_name='share_settings'
    )
    op.drop_table('share_settings')