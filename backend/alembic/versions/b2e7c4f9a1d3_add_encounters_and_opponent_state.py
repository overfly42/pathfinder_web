"""add encounters and the state of an opponent

Revision ID: b2e7c4f9a1d3
Revises: a9d4e6b2c8f1
Create Date: 2027-01-01 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2e7c4f9a1d3'
down_revision: Union[str, Sequence[str], None] = 'a9d4e6b2c8f1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'encounters',
        sa.Column('campaign_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('state', sa.String(length=16), server_default='prepared', nullable=False),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("state IN ('prepared', 'active', 'done')", name='ck_encounter_state'),
        sa.ForeignKeyConstraint(['campaign_id'], ['campaigns.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_encounters_campaign_id', 'encounters', ['campaign_id'])
    op.create_index(
        'uq_encounter_active', 'encounters', ['campaign_id'], unique=True,
        postgresql_where=sa.text("state = 'active'"),
    )
    op.add_column(
        'campaign_characters', sa.Column('state', sa.String(length=16), server_default='prepared', nullable=False)
    )
    op.create_check_constraint(
        'ck_campaign_character_state', 'campaign_characters', "state IN ('prepared', 'active', 'done')"
    )
    op.add_column('campaign_characters', sa.Column('encounter_id', sa.UUID(), nullable=True))
    op.create_foreign_key(
        'campaign_characters_encounter_id_fkey', 'campaign_characters', 'encounters', ['encounter_id'], ['id'],
        ondelete='SET NULL',
    )


def downgrade() -> None:
    op.drop_constraint('campaign_characters_encounter_id_fkey', 'campaign_characters', type_='foreignkey')
    op.drop_column('campaign_characters', 'encounter_id')
    op.drop_constraint('ck_campaign_character_state', 'campaign_characters', type_='check')
    op.drop_column('campaign_characters', 'state')
    op.drop_table('encounters')
