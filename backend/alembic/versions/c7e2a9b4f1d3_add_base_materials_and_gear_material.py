"""add base materials table and character gear material

Revision ID: c7e2a9b4f1d3
Revises: a3f9c2e7d1b4
Create Date: 2026-11-09 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c7e2a9b4f1d3'
down_revision: Union[str, Sequence[str], None] = 'a3f9c2e7d1b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'base_materials',
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('applies_to', sa.JSON(), nullable=False),
        sa.Column('restriction_note', sa.Text(), nullable=True),
        sa.Column('counts_as_masterwork', sa.Boolean(), nullable=False),
        sa.Column('price_modifiers', sa.JSON(), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.add_column('character_gear', sa.Column('material_id', sa.UUID(), nullable=True))
    op.create_foreign_key(
        'character_gear_material_id_fkey', 'character_gear', 'base_materials', ['material_id'], ['id']
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('character_gear_material_id_fkey', 'character_gear', type_='foreignkey')
    op.drop_column('character_gear', 'material_id')
    op.drop_table('base_materials')
