"""add character coin purse

Revision ID: c0a1d5e7f2b3
Revises: 76b7f8355ec4
Create Date: 2026-12-08 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c0a1d5e7f2b3'
down_revision: Union[str, Sequence[str], None] = '76b7f8355ec4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = ('coins_pp', 'coins_gp', 'coins_sp', 'coins_cp')


def upgrade() -> None:
    """Upgrade schema."""
    for column in COLUMNS:
        op.add_column('characters', sa.Column(column, sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    for column in reversed(COLUMNS):
        op.drop_column('characters', column)
