"""add symbols.group_name (nhóm ngành kiểu CTCK)

Revision ID: a1c3e5f7b902
Revises: 6064503c1db4
Create Date: 2026-12-15 11:30:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a1c3e5f7b902'
down_revision = '6064503c1db4'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('symbols', schema=None) as batch_op:
        batch_op.add_column(sa.Column('group_name', sa.String(length=64), nullable=True))
        batch_op.create_index(batch_op.f('ix_symbols_group_name'), ['group_name'], unique=False)


def downgrade():
    with op.batch_alter_table('symbols', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_symbols_group_name'))
        batch_op.drop_column('group_name')
