"""add clients, client_cash, client_positions, client_transactions, client_snapshots, client_actions, client_action_history
(quản lý danh mục khách hàng, giai đoạn 2–3; không có trường tên, số điện thoại, số tài khoản)

Revision ID: f4b6d8e0a2c3
Revises: e3a5c7d9f1b2
Create Date: 2026-12-25 18:00:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f4b6d8e0a2c3'
down_revision = 'e3a5c7d9f1b2'
branch_labels = None
depends_on = None


def _client_fk():
    return sa.ForeignKey('clients.id', ondelete='CASCADE')


def upgrade():
    op.create_table(
        'clients',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('code', sa.String(length=32), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('profile', sa.String(length=16), nullable=False),
        sa.Column('loss_limit_pct', sa.Double(), nullable=False),
        sa.Column('use_core', sa.Boolean(), nullable=False),
        sa.Column('horizon_years', sa.Double(), nullable=True),
        sa.Column('stable_income', sa.Boolean(), nullable=True),
        sa.Column('has_emergency_fund', sa.Boolean(), nullable=True),
        sa.Column('high_interest_debt', sa.Boolean(), nullable=True),
        sa.Column('maintenance_pct', sa.Double(), nullable=False),
        sa.Column('fee_pct', sa.Double(), nullable=False),
        sa.Column('consent_date', sa.Date(), nullable=True),
        sa.Column('last_review_date', sa.Date(), nullable=True),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code'),
    )
    op.create_table(
        'client_cash',
        sa.Column('client_id', sa.Integer(), _client_fk(), nullable=False),
        sa.Column('ledger_cash', sa.Double(), nullable=False),
        sa.Column('margin_debt', sa.Double(), nullable=True),
        sa.Column('margin_rate_pct', sa.Double(), nullable=True),
        sa.Column('needs', sa.Text(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('client_id'),
    )
    op.create_table(
        'client_positions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('client_id', sa.Integer(), _client_fk(), nullable=False),
        sa.Column('symbol', sa.String(length=20), nullable=False),
        sa.Column('bucket', sa.String(length=16), nullable=False),
        sa.Column('qty', sa.BigInteger(), nullable=False),
        sa.Column('settled_qty', sa.BigInteger(), nullable=False),
        sa.Column('avg_cost', sa.Double(), nullable=True),
        sa.Column('stop_loss', sa.Double(), nullable=True),
        sa.Column('target', sa.Double(), nullable=True),
        sa.Column('setup', sa.String(length=16), nullable=True),
        sa.Column('buy_date', sa.Date(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('client_id', 'symbol', name='uq_client_positions_symbol'),
    )
    op.create_index('ix_client_positions_client_id', 'client_positions', ['client_id'])
    op.create_table(
        'client_transactions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('client_id', sa.Integer(), _client_fk(), nullable=False),
        sa.Column('date', sa.Date(), nullable=False),
        sa.Column('kind', sa.String(length=8), nullable=False),
        sa.Column('symbol', sa.String(length=20), nullable=True),
        sa.Column('qty', sa.BigInteger(), nullable=True),
        sa.Column('price', sa.Double(), nullable=True),
        sa.Column('amount', sa.Double(), nullable=False),
        sa.Column('fee', sa.Double(), nullable=False),
        sa.Column('tax', sa.Double(), nullable=False),
        sa.Column('settle_date', sa.Date(), nullable=True),
        sa.Column('bucket', sa.String(length=16), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_client_transactions_client_id', 'client_transactions', ['client_id'])
    op.create_table(
        'client_snapshots',
        sa.Column('client_id', sa.Integer(), _client_fk(), nullable=False),
        sa.Column('time', sa.Integer(), nullable=False),
        sa.Column('assets', sa.Double(), nullable=True),
        sa.Column('net_flow', sa.Double(), nullable=True),
        sa.Column('asset_index', sa.Double(), nullable=True),
        sa.Column('peak_index', sa.Double(), nullable=True),
        sa.Column('drawdown_pct', sa.Double(), nullable=True),
        sa.Column('core_pct', sa.Double(), nullable=True),
        sa.Column('flex_actual_pct', sa.Double(), nullable=True),
        sa.Column('flex_target_pct', sa.Double(), nullable=True),
        sa.Column('open_risk_pct', sa.Double(), nullable=True),
        sa.Column('missing', sa.Text(), nullable=True),
        sa.Column('computed_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('client_id', 'time'),
    )
    op.create_table(
        'client_actions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('client_id', sa.Integer(), _client_fk(), nullable=False),
        sa.Column('time', sa.Integer(), nullable=False),
        sa.Column('key', sa.String(length=64), nullable=False),
        sa.Column('kind', sa.String(length=32), nullable=False),
        sa.Column('level', sa.String(length=16), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('basis', sa.Text(), nullable=True),
        sa.Column('proposal', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('reviewer', sa.String(length=64), nullable=True),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('client_id', 'time', 'key', name='uq_client_actions_key'),
    )
    op.create_index('ix_client_actions_client_id', 'client_actions', ['client_id'])
    op.create_index('ix_client_actions_time', 'client_actions', ['time'])
    op.create_table(
        'client_action_history',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('action_id', sa.Integer(), sa.ForeignKey('client_actions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('client_id', sa.Integer(), _client_fk(), nullable=False),
        sa.Column('from_status', sa.String(length=16), nullable=True),
        sa.Column('to_status', sa.String(length=16), nullable=False),
        sa.Column('reviewer', sa.String(length=64), nullable=True),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('changed_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_client_action_history_action_id', 'client_action_history', ['action_id'])
    op.create_index('ix_client_action_history_client_id', 'client_action_history', ['client_id'])


def downgrade():
    op.drop_table('client_action_history')
    op.drop_table('client_actions')
    op.drop_table('client_snapshots')
    op.drop_table('client_transactions')
    op.drop_table('client_positions')
    op.drop_table('client_cash')
    op.drop_table('clients')
