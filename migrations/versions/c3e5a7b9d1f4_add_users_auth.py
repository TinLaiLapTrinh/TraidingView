"""users, auth: tài khoản (admin / client, chờ duyệt), quyền từng mục, công tắc chung, phiên đăng nhập, cài đặt riêng từng tài
khoản, hạn mức token AI mỗi ngày (người dùng chốt 28/12/2026)

- Thêm users, user_permissions, permission_settings, refresh_tokens, user_settings, ai_usage.
- assistant_chats: thêm user_id (chủ của chat). Chat cũ để trống: `flask create-admin` gán cho admin đầu tiên.

Migration chỉ dựng bảng, không tạo tài khoản nào: tạo admin đầu tiên bằng `flask --app run.py create-admin EMAIL`.
Downgrade bỏ các bảng, cột mới (mất hết tài khoản, quyền, cài đặt đã đồng bộ).

Revision ID: c3e5a7b9d1f4
Revises: a7c9e1f3b5d8
Create Date: 2026-12-28 18:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision = 'c3e5a7b9d1f4'
down_revision = 'a7c9e1f3b5d8'
branch_labels = None
depends_on = None

LONG_TEXT = sa.Text().with_variant(mysql.MEDIUMTEXT(), "mysql")  # như models.LONG_TEXT: TEXT của MySQL chỉ chứa 64 KB


def upgrade():
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=True),
        sa.Column('password_hash', sa.String(length=255), nullable=True),
        sa.Column('google_sub', sa.String(length=64), nullable=True),
        sa.Column('role', sa.String(length=16), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('note', sa.String(length=255), nullable=True),
        sa.Column('ai_token_limit', sa.Integer(), nullable=True),
        sa.Column('token_version', sa.Integer(), nullable=False),
        sa.Column('settings_version', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.Column('approved_at', sa.DateTime(), nullable=True),
        sa.Column('approved_by', sa.Integer(), nullable=True),
        sa.Column('last_login_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email'),
        sa.UniqueConstraint('google_sub'),
    )
    op.create_table(
        'user_permissions',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('perm', sa.String(length=64), nullable=False),
        sa.Column('granted_at', sa.DateTime(), nullable=True),
        sa.Column('granted_by', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'perm'),
    )
    op.create_table(
        'permission_settings',
        sa.Column('perm', sa.String(length=64), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False),
        sa.Column('default_grant', sa.Boolean(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('perm'),
    )
    op.create_table(
        'refresh_tokens',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('last_used_at', sa.DateTime(), nullable=True),
        sa.Column('revoked_at', sa.DateTime(), nullable=True),
        sa.Column('user_agent', sa.String(length=255), nullable=True),
        sa.Column('ip', sa.String(length=64), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('token_hash'),
    )
    with op.batch_alter_table('refresh_tokens') as b:
        b.create_index(b.f('ix_refresh_tokens_user_id'), ['user_id'], unique=False)
    op.create_table(
        'user_settings',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=128), nullable=False),
        sa.Column('value', LONG_TEXT, nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'name'),
    )
    op.create_table(
        'ai_usage',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('tokens', sa.BigInteger(), nullable=False),
        sa.Column('requests', sa.Integer(), nullable=False),
        sa.Column('estimated', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'day'),
    )
    with op.batch_alter_table('assistant_chats') as b:
        b.add_column(sa.Column('user_id', sa.Integer(), nullable=True))
        b.create_index(b.f('ix_assistant_chats_user_id'), ['user_id'], unique=False)


def downgrade():
    with op.batch_alter_table('assistant_chats') as b:
        b.drop_index(b.f('ix_assistant_chats_user_id'))
        b.drop_column('user_id')
    op.drop_table('ai_usage')
    op.drop_table('user_settings')
    with op.batch_alter_table('refresh_tokens') as b:
        b.drop_index(b.f('ix_refresh_tokens_user_id'))
    op.drop_table('refresh_tokens')
    op.drop_table('permission_settings')
    op.drop_table('user_permissions')
    op.drop_table('users')
