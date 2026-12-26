"""add signal_entries (trang Tín hiệu: tối đa ~20 mã gần nhất)

Revision ID: d2f4a6b8c0e1
Revises: c7e9a1b3d5f2
Create Date: 2026-12-25 11:00:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'd2f4a6b8c0e1'
down_revision = 'c7e9a1b3d5f2'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'signal_entries',
        sa.Column('ticker', sa.String(length=32), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('price', sa.Double(), nullable=False),
        sa.Column('support', sa.Double(), nullable=True),
        sa.Column('resistance', sa.Double(), nullable=True),
        sa.Column('last_price', sa.Double(), nullable=True),
        sa.Column('note', sa.String(length=255), nullable=True),
        sa.Column('signaled_at', sa.DateTime(), nullable=False),
        sa.Column('removed_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('ticker'),
    )
    with op.batch_alter_table('signal_entries', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_signal_entries_signaled_at'), ['signaled_at'], unique=False)


def downgrade():
    with op.batch_alter_table('signal_entries', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_signal_entries_signaled_at'))
    op.drop_table('signal_entries')
