"""add sectors, sector_candles (chỉ số nhóm ngành tính sẵn)

Revision ID: c7e9a1b3d5f2
Revises: b4d8f2a6c1e3
Create Date: 2026-12-23 20:00:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c7e9a1b3d5f2'
down_revision = 'b4d8f2a6c1e3'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'sectors',
        sa.Column('code', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=64), nullable=False),
        sa.Column('members', sa.Text(), nullable=False),
        sa.Column('market_cap', sa.BigInteger(), nullable=True),
        sa.Column('last_time', sa.Integer(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('code'),
    )
    op.create_table(
        'sector_candles',
        sa.Column('code', sa.String(length=64), nullable=False),
        sa.Column('time', sa.Integer(), nullable=False),
        sa.Column('open', sa.Double(), nullable=False),
        sa.Column('high', sa.Double(), nullable=False),
        sa.Column('low', sa.Double(), nullable=False),
        sa.Column('close', sa.Double(), nullable=False),
        sa.Column('volume', sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint('code', 'time'),
    )


def downgrade():
    op.drop_table('sector_candles')
    op.drop_table('sectors')
