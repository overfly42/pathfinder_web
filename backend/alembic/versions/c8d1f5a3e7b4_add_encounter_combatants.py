"""add the turn order of an encounter

Revision ID: c8d1f5a3e7b4
Revises: b2e7c4f9a1d3
Create Date: 2027-01-01 23:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c8d1f5a3e7b4'
down_revision: Union[str, Sequence[str], None] = 'b2e7c4f9a1d3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('encounters', sa.Column('round', sa.Integer(), server_default='0', nullable=False))
    op.create_table(
        'encounter_combatants',
        sa.Column('encounter_id', sa.UUID(), nullable=False),
        sa.Column('campaign_character_id', sa.UUID(), nullable=False),
        sa.Column('initiative', sa.Integer(), nullable=False),
        sa.Column('initiative_bonus', sa.Integer(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('is_current', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['encounter_id'], ['encounters.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['campaign_character_id'], ['campaign_characters.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('campaign_character_id', name='uq_encounter_combatant'),
    )
    op.create_index('ix_encounter_combatants_encounter_id', 'encounter_combatants', ['encounter_id'])


def downgrade() -> None:
    op.drop_table('encounter_combatants')
    op.drop_column('encounters', 'round')
