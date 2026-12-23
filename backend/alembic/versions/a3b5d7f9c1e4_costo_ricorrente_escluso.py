"""Periodi esclusi dei costi ricorrenti

Revision ID: a3b5d7f9c1e4
Revises: f2a4c6e8b0d2
Create Date: 2026-12-23 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a3b5d7f9c1e4'
down_revision: Union[str, Sequence[str], None] = 'f2a4c6e8b0d2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'costo_ricorrente_escluso',
        sa.Column('ricorrenza_id', sa.Integer(), nullable=False),
        sa.Column('periodo_riferimento', sa.String(length=7), nullable=False),
        sa.ForeignKeyConstraint(
            ['ricorrenza_id'],
            ['costo_ricorrente.id'],
            name='fk_costo_ricorrente_escluso_ricorrenza_id'
        ),
        sa.PrimaryKeyConstraint('ricorrenza_id', 'periodo_riferimento')
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('costo_ricorrente_escluso')
