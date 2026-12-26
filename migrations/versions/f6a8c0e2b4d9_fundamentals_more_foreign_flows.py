"""fundamentals: thêm 21 cột kiểu Vietstock / FireAnt; bảng foreign_flows (khối ngoại từng phiên)

Người dùng yêu cầu 26/12/2026: bộ lọc thêm tiêu chí cơ bản và dòng tiền tham khảo Vietstock, FireAnt (biên lợi nhuận gộp,
tăng trưởng lợi nhuận quý, beta, thanh toán hiện hành, ROIC, khối ngoại mua ròng N phiên, % sở hữu nước ngoài, room còn lại).
Cột cơ bản lấy từ TradingView (refresh-fundamentals), khối ngoại từ VNDirect (refresh-foreign).

Revision ID: f6a8c0e2b4d9
Revises: e2a4c6e8f0b3
Create Date: 2026-12-26
"""
import sqlalchemy as sa
from alembic import op

revision = 'f6a8c0e2b4d9'
down_revision = 'e2a4c6e8f0b3'
branch_labels = None
depends_on = None

NEW_FUND = [
    'gross_margin', 'operating_margin', 'roic', 'current_ratio', 'quick_ratio', 'beta', 'bvps', 'p_fcf', 'payout_ratio',
    'net_income_growth', 'net_income_growth_q', 'revenue_growth_q', 'eps_growth_q', 'revenue', 'net_income', 'total_assets',
    'total_equity', 'total_debt', 'free_cash_flow', 'shares_outstanding', 'float_shares',
]


def upgrade():
    with op.batch_alter_table('fundamentals') as batch:
        for name in NEW_FUND:
            batch.add_column(sa.Column(name, sa.Double(), nullable=True))
    op.create_table(
        'foreign_flows',
        sa.Column('symbol', sa.String(length=20), nullable=False),
        sa.Column('time', sa.Integer(), nullable=False),
        sa.Column('buy_value', sa.Double(), nullable=True),
        sa.Column('sell_value', sa.Double(), nullable=True),
        sa.Column('net_value', sa.Double(), nullable=True),
        sa.Column('buy_volume', sa.BigInteger(), nullable=True),
        sa.Column('sell_volume', sa.BigInteger(), nullable=True),
        sa.Column('total_room', sa.BigInteger(), nullable=True),
        sa.Column('current_room', sa.BigInteger(), nullable=True),
        sa.PrimaryKeyConstraint('symbol', 'time'),
    )
    op.create_index('ix_foreign_flows_time', 'foreign_flows', ['time'])


def downgrade():
    op.drop_index('ix_foreign_flows_time', table_name='foreign_flows')
    op.drop_table('foreign_flows')
    with op.batch_alter_table('fundamentals') as batch:
        for name in reversed(NEW_FUND):
            batch.drop_column(name)
