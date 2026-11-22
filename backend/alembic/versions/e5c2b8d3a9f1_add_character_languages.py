"""add character languages

Roadmap slice 12: the languages a character chose for its slots (IN bonus,
Sprachenkunde ranks, Kosmopolit, ...). Automatic languages are computed,
not stored.

Revision ID: e5c2b8d3a9f1
Revises: d8a4f1c6e2b7
Create Date: 2026-11-22 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5c2b8d3a9f1'
down_revision: Union[str, Sequence[str], None] = 'd8a4f1c6e2b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'character_languages',
        sa.Column('character_id', sa.UUID(), nullable=False),
        sa.Column('language_id', sa.UUID(), nullable=False),
        sa.Column('slot', sa.String(length=64), nullable=False),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['character_id'], ['characters.id']),
        sa.ForeignKeyConstraint(['language_id'], ['base_languages.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('character_id', 'language_id'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('character_languages')
