"""add custom affliction fields to character effects

Revision ID: d4b8f1a6c3e7
Revises: c0a1d5e7f2b3
Create Date: 2026-12-28 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4b8f1a6c3e7'
down_revision: Union[str, Sequence[str], None] = 'c0a1d5e7f2b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = (
    ('custom_name', sa.String(255)),
    ('custom_type', sa.String(16)),
    ('save_type', sa.String(8)),
    ('save_dc', sa.Integer()),
    ('damage_ability', sa.String(2)),
    ('damage_kind', sa.String(16)),
    ('damage_dice', sa.String(16)),
    ('saves_remaining', sa.Integer()),
)


def upgrade() -> None:
    """Upgrade schema."""
    for name, type_ in COLUMNS:
        op.add_column('character_effects', sa.Column(name, type_, nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    for name, _ in reversed(COLUMNS):
        op.drop_column('character_effects', name)
