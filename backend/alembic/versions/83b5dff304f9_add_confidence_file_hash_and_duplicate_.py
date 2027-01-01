"""add confidence file hash and duplicate link

Revision ID: 83b5dff304f9
Revises: a8bbc19b76fb
Create Date: 2027-01-01 18:20:27.835603

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '83b5dff304f9'
down_revision: Union[str, Sequence[str], None] = 'a8bbc19b76fb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('invoices', sa.Column('confidence', sa.String(length=16), server_default='low', nullable=False))
    op.add_column('invoices', sa.Column('file_hash', sa.String(length=64), server_default='', nullable=False))
    op.add_column('invoices', sa.Column('duplicate_of_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_invoices_file_hash'), 'invoices', ['file_hash'], unique=False)
    op.create_foreign_key(
        'fk_invoices_duplicate_of_id',
        'invoices',
        'invoices',
        ['duplicate_of_id'],
        ['id'],
        ondelete='SET NULL',
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('fk_invoices_duplicate_of_id', 'invoices', type_='foreignkey')
    op.drop_index(op.f('ix_invoices_file_hash'), table_name='invoices')
    op.drop_column('invoices', 'duplicate_of_id')
    op.drop_column('invoices', 'file_hash')
    op.drop_column('invoices', 'confidence')
