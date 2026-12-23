"""merge agriculture and FD savings transfer migrations

Revision ID: 50c16270cdf4
Revises: 64923dbe4b33, b2c9e74a613f
Create Date: 2026-12-23 10:46:37.627900

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '50c16270cdf4'
down_revision: Union[str, Sequence[str], None] = ('64923dbe4b33', 'b2c9e74a613f')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
