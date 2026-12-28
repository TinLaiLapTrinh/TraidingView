"""portfolio nav, trades: tiền hai tiểu khoản, tiểu khoản của mã, sổ lệnh Mua/Bán, ảnh chụp NAV mỗi ngày
(người dùng chốt 28/12/2026 theo ảnh mẫu bảng PMS/RMS, đổi lại quyết định "xóa hẳn tiền/margin" ngày 26/12/2026)

- clients: thêm cash_normal, cash_margin, margin_debt (đồng, trống = chưa nhập).
- client_positions: thêm account ("thuong" | "margin", dòng cũ thành "thuong"); khóa duy nhất đổi thành (khách, tiểu khoản, mã).
- Thêm client_trades (sổ lệnh), client_nav_snapshots (NAV từng phiên, kèm nạp/rút để tính lợi nhuận).

Downgrade bỏ các cột, bảng mới. Khách có cùng một mã ở hai tiểu khoản thì downgrade lỗi ở khóa duy nhất cũ: gộp tay trước.

Revision ID: a7c9e1f3b5d8
Revises: f6a8c0e2b4d9
Create Date: 2026-12-28 10:00:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a7c9e1f3b5d8'
down_revision = 'f6a8c0e2b4d9'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('clients') as b:
        b.add_column(sa.Column('cash_normal', sa.Double(), nullable=True))
        b.add_column(sa.Column('cash_margin', sa.Double(), nullable=True))
        b.add_column(sa.Column('margin_debt', sa.Double(), nullable=True))

    with op.batch_alter_table('client_positions') as b:
        b.add_column(sa.Column('account', sa.String(length=8), nullable=False, server_default='thuong'))
        # Tạo khóa mới trước rồi mới bỏ khóa cũ: MySQL luôn còn chỉ mục bắt đầu bằng client_id cho khóa ngoại.
        b.create_unique_constraint('uq_client_positions_account_symbol', ['client_id', 'account', 'symbol'])
        b.drop_constraint('uq_client_positions_symbol', type_='unique')

    op.create_table(
        'client_trades',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('client_id', sa.Integer(), nullable=False),
        sa.Column('account', sa.String(length=8), nullable=False),
        sa.Column('symbol', sa.String(length=20), nullable=False),
        sa.Column('side', sa.String(length=4), nullable=False),
        sa.Column('trade_date', sa.Date(), nullable=False),
        sa.Column('qty', sa.BigInteger(), nullable=False),
        sa.Column('price', sa.Double(), nullable=False),
        sa.Column('fee', sa.Double(), nullable=True),
        sa.Column('cost_basis', sa.Double(), nullable=True),
        sa.Column('realized_pnl', sa.Double(), nullable=True),
        sa.Column('cash_change', sa.Double(), nullable=True),
        sa.Column('debt_change', sa.Double(), nullable=True),
        sa.Column('note', sa.String(length=200), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['client_id'], ['clients.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_client_trades_client_id', 'client_trades', ['client_id'])

    op.create_table(
        'client_nav_snapshots',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('client_id', sa.Integer(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('nav', sa.Double(), nullable=False),
        sa.Column('cash', sa.Double(), nullable=False),
        sa.Column('stock_value', sa.Double(), nullable=False),
        sa.Column('margin_debt', sa.Double(), nullable=False),
        sa.Column('flow', sa.Double(), nullable=False),
        sa.Column('complete', sa.Boolean(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['client_id'], ['clients.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('client_id', 'day', name='uq_client_nav_day'),
    )
    op.create_index('ix_client_nav_snapshots_client_id', 'client_nav_snapshots', ['client_id'])


def downgrade():
    op.drop_index('ix_client_nav_snapshots_client_id', table_name='client_nav_snapshots')
    op.drop_table('client_nav_snapshots')
    op.drop_index('ix_client_trades_client_id', table_name='client_trades')
    op.drop_table('client_trades')

    with op.batch_alter_table('client_positions') as b:
        b.create_unique_constraint('uq_client_positions_symbol', ['client_id', 'symbol'])
        b.drop_constraint('uq_client_positions_account_symbol', type_='unique')
        b.drop_column('account')

    with op.batch_alter_table('clients') as b:
        b.drop_column('margin_debt')
        b.drop_column('cash_margin')
        b.drop_column('cash_normal')
