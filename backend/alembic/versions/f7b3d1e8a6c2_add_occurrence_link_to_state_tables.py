"""add occurrence link to the character state tables

Revision ID: f7b3d1e8a6c2
Revises: e5a2c7d9f4b1
Create Date: 2027-01-01 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f7b3d1e8a6c2'
down_revision: Union[str, Sequence[str], None] = 'e5a2c7d9f4b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATE_TABLES = (
    'character_gear',
    'character_wands',
    'character_effects',
    'character_ability_usages',
    'character_ability_damage',
    'character_spell_preparations',
    'character_spell_slot_usages',
)

# table: (old constraint name, new name, columns after character_id)
UNIQUES = {
    'character_gear': ('character_gear_character_id_item_id_key', 'uq_character_gear', ['item_id']),
    'character_ability_usages': (
        'character_ability_usages_character_id_source_type_source_id_key',
        'uq_character_ability_usage',
        ['source_type', 'source_id'],
    ),
    'character_ability_damage': (
        'character_ability_damage_character_id_ability_kind_key',
        'uq_character_ability_damage',
        ['ability', 'kind'],
    ),
    'character_spell_preparations': (
        'character_spell_preparations_character_id_base_class_id_spe_key',
        'uq_character_spell_preparation',
        ['base_class_id', 'spell_id', 'slot_grade'],
    ),
    'character_spell_slot_usages': (
        'character_spell_slot_usages_character_id_base_class_id_grad_key',
        'uq_character_spell_slot_usage',
        ['base_class_id', 'grade'],
    ),
}


def _open_index(where: str) -> None:
    op.drop_index('uq_campaign_character_open', table_name='campaign_characters')
    op.create_index(
        'uq_campaign_character_open',
        'campaign_characters',
        ['character_id'],
        unique=True,
        postgresql_where=sa.text(where),
    )


def _gear_ability_fk(ondelete: str | None) -> None:
    name = 'character_gear_special_abilities_gear_id_fkey'
    op.drop_constraint(name, 'character_gear_special_abilities', type_='foreignkey')
    op.create_foreign_key(
        name, 'character_gear_special_abilities', 'character_gear', ['gear_id'], ['id'], ondelete=ondelete
    )


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('campaign_characters', sa.Column('name', sa.String(length=255), nullable=True))
    op.add_column('campaign_characters', sa.Column('damage_taken', sa.Integer(), server_default='0', nullable=False))
    op.add_column(
        'campaign_characters', sa.Column('temporary_hit_points', sa.Integer(), server_default='0', nullable=False)
    )
    _open_index('ended_at IS NULL AND name IS NULL')
    op.create_unique_constraint('uq_campaign_character_id_character', 'campaign_characters', ['id', 'character_id'])
    _gear_ability_fk('CASCADE')

    for table in STATE_TABLES:
        op.add_column(table, sa.Column('campaign_character_id', sa.UUID(), nullable=True))
        op.create_foreign_key(
            f'fk_{table}_occurrence',
            table,
            'campaign_characters',
            ['campaign_character_id', 'character_id'],
            ['id', 'character_id'],
            ondelete='CASCADE',
        )
    for table, (old, new, columns) in UNIQUES.items():
        op.drop_constraint(old, table, type_='unique')
        op.create_unique_constraint(
            new, table, ['character_id', 'campaign_character_id', *columns], postgresql_nulls_not_distinct=True
        )


def downgrade() -> None:
    """Downgrade schema. Occurrences can't be represented before this
    revision, so they are deleted together with their rows."""
    op.execute('DELETE FROM campaign_characters WHERE name IS NOT NULL')
    for table, (old, new, columns) in UNIQUES.items():
        op.drop_constraint(new, table, type_='unique')
        op.create_unique_constraint(old, table, ['character_id', *columns])
    for table in STATE_TABLES:
        op.drop_constraint(f'fk_{table}_occurrence', table, type_='foreignkey')
        op.drop_column(table, 'campaign_character_id')
    _gear_ability_fk(None)
    op.drop_constraint('uq_campaign_character_id_character', 'campaign_characters', type_='unique')
    _open_index('ended_at IS NULL')
    op.drop_column('campaign_characters', 'temporary_hit_points')
    op.drop_column('campaign_characters', 'damage_taken')
    op.drop_column('campaign_characters', 'name')
