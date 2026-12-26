"""signal_entries: cột strategy (chiến lược Ichimoku Trịnh Phát của điểm mua)

Trang Tín hiệu lọc theo 5 chiến lược của tài liệu Ichimoku Trịnh Phát (người dùng chốt 26/12/2026). Mỗi chiến lược cắt lỗ / chốt
lời một kiểu (Chikou chui mây, giá cắt xuống Kijun, thủng dưới hỗ trợ 4%...) nên mục phải nhớ nó vào theo chiến lược nào. Mục cũ
và mục gia tăng để trống: vẫn cắt lỗ / chốt lời theo giá cắt lỗ và mục tiêu đã lưu.

Revision ID: c8e0a2b4d6f8
Revises: b7d9f1a3c5e2
Create Date: 2026-12-26
"""
import sqlalchemy as sa
from alembic import op

revision = 'c8e0a2b4d6f8'
down_revision = 'b7d9f1a3c5e2'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('signal_entries') as batch:
        batch.add_column(sa.Column('strategy', sa.String(length=16), nullable=True))


def downgrade():
    with op.batch_alter_table('signal_entries') as batch:
        batch.drop_column('strategy')
