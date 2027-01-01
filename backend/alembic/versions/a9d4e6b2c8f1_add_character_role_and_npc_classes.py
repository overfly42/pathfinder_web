"""add character role, npc classes and monsters

Revision ID: a9d4e6b2c8f1
Revises: f7b3d1e8a6c2
Create Date: 2027-01-01 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9d4e6b2c8f1'
down_revision: Union[str, Sequence[str], None] = 'f7b3d1e8a6c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Every existing character is a player character."""
    op.add_column('characters', sa.Column('role', sa.String(length=16), server_default='player', nullable=False))
    op.alter_column('characters', 'user_id', existing_type=sa.UUID(), nullable=True)
    op.create_check_constraint('ck_character_role', 'characters', "role IN ('player', 'npc', 'monster')")
    op.create_check_constraint(
        'ck_character_user_only_for_players', 'characters', "(role = 'player') = (user_id IS NOT NULL)"
    )
    op.add_column('base_classes', sa.Column('is_npc_class', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('base_classes', sa.Column('creature_type', sa.String(length=64), nullable=True))
    op.add_column('base_creatures', sa.Column('race_id', sa.UUID(), nullable=True))
    op.add_column('base_creatures', sa.Column('good_saves', sa.JSON(), nullable=True))
    op.create_unique_constraint('base_creatures_race_id_key', 'base_creatures', ['race_id'])
    op.create_foreign_key('base_creatures_race_id_fkey', 'base_creatures', 'base_races', ['race_id'], ['id'])
    op.create_table(
        'character_stat_blocks',
        sa.Column('character_id', sa.UUID(), nullable=False),
        sa.Column('challenge_rating', sa.String(length=8), nullable=False),
        sa.Column('experience', sa.Integer(), nullable=False),
        sa.Column('environment', sa.Text(), nullable=True),
        sa.Column('organization', sa.Text(), nullable=True),
        sa.Column('treasure', sa.Text(), nullable=True),
        sa.Column('special_abilities', sa.JSON(), nullable=False),
        sa.Column('printed', sa.JSON(), nullable=False),
        sa.Column('corrections', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('source', sa.String(length=255), nullable=False),
        sa.Column('prd_url', sa.String(length=512), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['character_id'], ['characters.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('character_id'),
    )


def downgrade() -> None:
    """Fails on `user_id` while NPCs or monsters exist: they have no user to
    go back to, and deleting them is not this migration's decision."""
    op.drop_table('character_stat_blocks')
    op.drop_constraint('base_creatures_race_id_fkey', 'base_creatures', type_='foreignkey')
    op.drop_constraint('base_creatures_race_id_key', 'base_creatures', type_='unique')
    op.drop_column('base_creatures', 'good_saves')
    op.drop_column('base_creatures', 'race_id')
    op.drop_column('base_classes', 'creature_type')
    op.drop_column('base_classes', 'is_npc_class')
    op.drop_constraint('ck_character_user_only_for_players', 'characters', type_='check')
    op.drop_constraint('ck_character_role', 'characters', type_='check')
    op.alter_column('characters', 'user_id', existing_type=sa.UUID(), nullable=False)
    op.drop_column('characters', 'role')
