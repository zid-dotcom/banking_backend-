"""merge savings and share settings heads

Revision ID: 1531c8421ed3
Revises: a94c0d1e6f32, cfef62fe21a6
Create Date: 2026-12-03 16:29:19.032099

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1531c8421ed3'
down_revision: Union[str, Sequence[str], None] = ('a94c0d1e6f32', 'cfef62fe21a6')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
