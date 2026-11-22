"""add language catalog

Roadmap slice 12: `base_languages` plus the link tables saying which race
speaks/may pick which language and which racial trait or class ability
adds, offers or removes one; `base_races.any_bonus_language` for races that
may pick any non-secret language (Mensch). Catalog only — the character's
chosen languages follow in a later revision.

Revision ID: d8a4f1c6e2b7
Revises: c7e2a9b4f1d3
Create Date: 2026-11-22 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd8a4f1c6e2b7'
down_revision: Union[str, Sequence[str], None] = 'c7e2a9b4f1d3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    ]


def _link_table(name: str, owner_column: str, owner_table: str) -> None:
    op.create_table(
        name,
        sa.Column(owner_column, sa.UUID(), nullable=False),
        sa.Column('language_id', sa.UUID(), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint([owner_column], [f'{owner_table}.id']),
        sa.ForeignKeyConstraint(['language_id'], ['base_languages.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(owner_column, 'language_id'),
    )


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'base_languages',
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('is_secret', sa.Boolean(), nullable=False),
        sa.Column('source', sa.String(length=255), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name'),
    )
    _link_table('base_race_languages', 'race_id', 'base_races')
    _link_table('base_race_ability_languages', 'ability_id', 'base_race_abilities')
    _link_table('base_class_ability_languages', 'ability_id', 'base_class_abilities')
    op.add_column(
        'base_races',
        sa.Column('any_bonus_language', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('base_races', 'any_bonus_language')
    op.drop_table('base_class_ability_languages')
    op.drop_table('base_race_ability_languages')
    op.drop_table('base_race_languages')
    op.drop_table('base_languages')
