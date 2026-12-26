"""signal_events: lịch sử thay đổi của mục trên trang Tín hiệu

Người dùng yêu cầu 26/12/2026: bấm vào mã trên trang Tín hiệu thì xem dữ liệu đã báo về mã đó và lịch sử thay đổi (báo, cắt lỗ,
mục tiêu, bán 1/2, đóng, ghi chú). Mỗi dòng là một thay đổi, chữ viết sẵn; xóa mục thì xóa theo.

Revision ID: e2a4c6e8f0b3
Revises: d9f1b3c5e7a0
Create Date: 2026-12-26
"""
import sqlalchemy as sa
from alembic import op

revision = 'e2a4c6e8f0b3'
down_revision = 'd9f1b3c5e7a0'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'signal_events',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('entry_id', sa.Integer(), nullable=False),
        sa.Column('at', sa.DateTime(), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('text', sa.String(length=255), nullable=False),
        sa.ForeignKeyConstraint(['entry_id'], ['signal_entries.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_signal_events_entry_id', 'signal_events', ['entry_id'])


def downgrade():
    op.drop_index('ix_signal_events_entry_id', table_name='signal_events')
    op.drop_table('signal_events')
