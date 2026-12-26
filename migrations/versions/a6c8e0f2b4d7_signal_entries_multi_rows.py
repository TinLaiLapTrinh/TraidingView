"""signal_entries: nhiều mục mỗi mã (mục gia tăng), cắt lỗ ATR, mục tiêu

Người dùng chốt 26/12/2026. Khóa chính đổi từ ticker sang id tự tăng nên dựng bảng mới, chép dữ liệu cũ (mọi mục cũ là "buy",
chưa có ATR, cắt lỗ, mục tiêu: lần quét sau tự điền), xóa bảng cũ rồi đổi tên. Cách này chạy được trên cả MySQL và SQLite.

Revision ID: a6c8e0f2b4d7
Revises: f4b6d8e0a2c3
Create Date: 2026-12-26 12:00:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a6c8e0f2b4d7'
down_revision = 'f4b6d8e0a2c3'
branch_labels = None
depends_on = None

OLD_COLS = "ticker, status, price, support, resistance, last_price, note, signaled_at, removed_at, updated_at"


def upgrade():
    op.create_table(
        'signal_entries_new',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('ticker', sa.String(length=32), nullable=False),
        sa.Column('kind', sa.String(length=8), nullable=False, server_default='buy'),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('price', sa.Double(), nullable=False),
        sa.Column('support', sa.Double(), nullable=True),
        sa.Column('resistance', sa.Double(), nullable=True),
        sa.Column('last_price', sa.Double(), nullable=True),
        sa.Column('atr', sa.Double(), nullable=True),
        sa.Column('stop', sa.Double(), nullable=True),
        sa.Column('target', sa.Double(), nullable=True),
        sa.Column('target_auto', sa.Double(), nullable=True),
        sa.Column('target_src', sa.String(length=64), nullable=True),
        sa.Column('target_manual', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('note', sa.String(length=255), nullable=True),
        sa.Column('signaled_at', sa.DateTime(), nullable=False),
        sa.Column('removed_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.execute(f"INSERT INTO signal_entries_new ({OLD_COLS}) SELECT {OLD_COLS} FROM signal_entries ORDER BY signaled_at")
    op.drop_table('signal_entries')
    op.rename_table('signal_entries_new', 'signal_entries')
    op.create_index('ix_signal_entries_ticker', 'signal_entries', ['ticker'], unique=False)
    op.create_index('ix_signal_entries_signaled_at', 'signal_entries', ['signaled_at'], unique=False)


def downgrade():
    # Bản cũ chỉ giữ một dòng mỗi mã: lấy mục mới nhất; "đạt mục tiêu" thành "đã loại".
    op.create_table(
        'signal_entries_old',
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
    op.execute(
        f"INSERT INTO signal_entries_old ({OLD_COLS}) "
        "SELECT ticker, CASE WHEN status = 'active' THEN 'active' ELSE 'removed' END, price, support, resistance, last_price, "
        "note, signaled_at, removed_at, updated_at FROM signal_entries "
        "WHERE id IN (SELECT m FROM (SELECT MAX(id) AS m FROM signal_entries GROUP BY ticker) AS latest)")
    op.drop_table('signal_entries')
    op.rename_table('signal_entries_old', 'signal_entries')
    op.create_index('ix_signal_entries_signaled_at', 'signal_entries', ['signaled_at'], unique=False)
