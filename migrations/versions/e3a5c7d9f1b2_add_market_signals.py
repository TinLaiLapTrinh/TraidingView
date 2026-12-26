"""add market_signals (tín hiệu thị trường cho quản lý danh mục: mỗi chỉ số một dòng mỗi phiên)

Revision ID: e3a5c7d9f1b2
Revises: d2f4a6b8c0e1
Create Date: 2026-12-25 12:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision = 'e3a5c7d9f1b2'
down_revision = 'd2f4a6b8c0e1'
branch_labels = None
depends_on = None

# Cùng kiểu với LONG_TEXT trong app/models.py: MEDIUMTEXT trên MySQL, TEXT trên SQLite.
LONG_TEXT = sa.Text().with_variant(mysql.MEDIUMTEXT(), "mysql")


def upgrade():
    op.create_table(
        'market_signals',
        sa.Column('index_code', sa.String(length=20), nullable=False),
        sa.Column('time', sa.Integer(), nullable=False),
        sa.Column('close', sa.Double(), nullable=True),
        sa.Column('sma_fast', sa.Double(), nullable=True),
        sa.Column('sma_slow', sa.Double(), nullable=True),
        sa.Column('vi_plus', sa.Double(), nullable=True),
        sa.Column('vi_minus', sa.Double(), nullable=True),
        sa.Column('rvgi', sa.Double(), nullable=True),
        sa.Column('rvgi_signal', sa.Double(), nullable=True),
        sa.Column('mid_medium', sa.Double(), nullable=True),
        sa.Column('mid_long', sa.Double(), nullable=True),
        sa.Column('state', sa.String(length=16), nullable=True),
        sa.Column('score', sa.Integer(), nullable=True),
        sa.Column('base_weight', sa.Double(), nullable=True),
        sa.Column('weight', sa.Double(), nullable=True),
        sa.Column('scenario', sa.String(length=32), nullable=True),
        sa.Column('narrow', sa.Boolean(), nullable=True),
        sa.Column('ease_score', sa.Integer(), nullable=True),
        sa.Column('ease_level', sa.String(length=16), nullable=True),
        sa.Column('ease_detail', sa.Text(), nullable=True),
        sa.Column('details', LONG_TEXT, nullable=True),
        sa.Column('source', sa.String(length=64), nullable=True),
        sa.Column('computed_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('index_code', 'time'),
    )


def downgrade():
    op.drop_table('market_signals')
