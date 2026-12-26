"""signal_entries: cột half_price, half_at (bán 1/2 ở mục tiêu)

Người dùng chốt 26/12/2026: điểm mua Ichimoku chạm mục tiêu thì bán một nửa (chốt lời một phần), phần còn lại giữ tới khi có
tín hiệu yếu của chiến lược rồi bán hết. Mục phải nhớ đã bán nửa đầu ở giá nào, lúc nào. Mục cũ, mục gia tăng để trống.

Revision ID: d9f1b3c5e7a0
Revises: c8e0a2b4d6f8
Create Date: 2026-12-26
"""
import sqlalchemy as sa
from alembic import op

revision = 'd9f1b3c5e7a0'
down_revision = 'c8e0a2b4d6f8'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('signal_entries') as batch:
        batch.add_column(sa.Column('half_price', sa.Double(), nullable=True))
        batch.add_column(sa.Column('half_at', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('signal_entries') as batch:
        batch.drop_column('half_at')
        batch.drop_column('half_price')
