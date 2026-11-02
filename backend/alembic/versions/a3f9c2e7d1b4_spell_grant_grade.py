"""spell grant grade

`base_class_spell_grants.grade`: the grade a granted spell is known at when
the grant fixes it itself (the Göttlicher Jäger's domain spells), instead of
the class's own spell list. Null for every existing row.

Revision ID: a3f9c2e7d1b4
Revises: e4b7c1d9a2f6
Create Date: 2026-11-02 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'a3f9c2e7d1b4'
down_revision: Union[str, Sequence[str], None] = 'e4b7c1d9a2f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('base_class_spell_grants', sa.Column('grade', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('base_class_spell_grants', 'grade')
