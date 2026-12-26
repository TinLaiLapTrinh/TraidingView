"""add assistant_chats, assistant_messages (lịch sử chat với trợ lý AI)

Revision ID: b4d8f2a6c1e3
Revises: a1c3e5f7b902
Create Date: 2026-12-23 16:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision = 'b4d8f2a6c1e3'
down_revision = 'a1c3e5f7b902'
branch_labels = None
depends_on = None

# Cùng kiểu với LONG_TEXT trong app/models.py: MEDIUMTEXT trên MySQL, TEXT trên SQLite.
LONG_TEXT = sa.Text().with_variant(mysql.MEDIUMTEXT(), "mysql")


def upgrade():
    op.create_table(
        'assistant_chats',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('ticker', sa.String(length=32), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('frame', sa.String(length=16), nullable=True),
        sa.Column('model', sa.String(length=96), nullable=True),
        sa.Column('context', LONG_TEXT, nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('assistant_chats', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_assistant_chats_ticker'), ['ticker'], unique=False)
        batch_op.create_index(batch_op.f('ix_assistant_chats_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_assistant_chats_updated_at'), ['updated_at'], unique=False)

    op.create_table(
        'assistant_messages',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('chat_id', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(length=16), nullable=False),
        sa.Column('content', LONG_TEXT, nullable=False),
        sa.Column('model', sa.String(length=96), nullable=True),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('error', sa.String(length=500), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['chat_id'], ['assistant_chats.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('assistant_messages', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_assistant_messages_chat_id'), ['chat_id'], unique=False)


def downgrade():
    with op.batch_alter_table('assistant_messages', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_assistant_messages_chat_id'))
    op.drop_table('assistant_messages')
    with op.batch_alter_table('assistant_chats', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_assistant_chats_updated_at'))
        batch_op.drop_index(batch_op.f('ix_assistant_chats_created_at'))
        batch_op.drop_index(batch_op.f('ix_assistant_chats_ticker'))
    op.drop_table('assistant_chats')
