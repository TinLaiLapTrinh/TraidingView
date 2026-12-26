"""simplify portfolio: bỏ tín hiệu thị trường, sổ giao dịch, tiền/margin, ảnh chụp, cảnh báo; thêm ghi chú mã và việc cần xử lý
(thiết kế trang quản trị người dùng chốt 26/12/2026, chọn "xóa hẳn" các phần cũ)

- Xóa bảng: market_signals, client_cash, client_transactions, client_snapshots, client_actions, client_action_history.
- clients: chỉ còn mã, ghi chú. client_positions: người dùng nhập trực tiếp (khối lượng, giá vốn, cắt lỗ, chặn lãi, ghi chú).
- Thêm portfolio_symbol_notes (ghi chú riêng từng mã ở tab Tổng hợp), portfolio_tasks (cột Việc cần xử lý).

Downgrade dựng lại các bảng cũ nhưng RỖNG (dữ liệu đã xóa không lấy lại được), kể cả clients và client_positions.

Revision ID: b7d9f1a3c5e2
Revises: a6c8e0f2b4d7
Create Date: 2026-12-26 14:00:00

"""
import importlib.util
import os

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b7d9f1a3c5e2'
down_revision = 'a6c8e0f2b4d7'
branch_labels = None
depends_on = None

DROPPED = ('client_action_history', 'client_actions', 'client_snapshots', 'client_transactions', 'client_cash',
           'market_signals')
CLIENT_COLUMNS = ('kind', 'profile', 'loss_limit_pct', 'use_core', 'horizon_years', 'stable_income', 'has_emergency_fund',
                  'high_interest_debt', 'maintenance_pct', 'fee_pct', 'consent_date', 'last_review_date', 'status')


def upgrade():
    for name in DROPPED:
        op.drop_table(name)

    with op.batch_alter_table('clients') as b:
        for col in CLIENT_COLUMNS:
            b.drop_column(col)

    with op.batch_alter_table('client_positions') as b:
        for col in ('bucket', 'settled_qty', 'setup', 'buy_date'):
            b.drop_column(col)
        b.alter_column('target', new_column_name='take_profit', existing_type=sa.Double(), existing_nullable=True)
        b.alter_column('qty', existing_type=sa.BigInteger(), nullable=True)
        b.add_column(sa.Column('note', sa.String(length=500), nullable=True))
        b.add_column(sa.Column('created_at', sa.DateTime(), nullable=True))

    op.create_table(
        'portfolio_symbol_notes',
        sa.Column('symbol', sa.String(length=20), nullable=False),
        sa.Column('note', sa.Text(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('symbol'),
    )
    op.create_table(
        'portfolio_tasks',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('content', sa.Text(), nullable=True),
        sa.Column('client_id', sa.Integer(), sa.ForeignKey('clients.id', ondelete='CASCADE'), nullable=True),
        sa.Column('symbol', sa.String(length=20), nullable=True),
        sa.Column('due_date', sa.Date(), nullable=True),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_portfolio_tasks_client_id', 'portfolio_tasks', ['client_id'])
    op.create_index('ix_portfolio_tasks_position', 'portfolio_tasks', ['position'])


def _old(filename):
    """Nạp migration cũ cùng thư mục để dựng lại bảng của nó khi downgrade."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    spec = importlib.util.spec_from_file_location(filename[:-3], path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def downgrade():
    op.drop_table('portfolio_tasks')
    op.drop_table('portfolio_symbol_notes')
    op.drop_table('client_positions')
    op.drop_table('clients')
    _old('e3a5c7d9f1b2_add_market_signals.py').upgrade()
    _old('f4b6d8e0a2c3_add_clients.py').upgrade()
