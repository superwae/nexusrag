"""add_conversation_tables

Revision ID: 20251109_0006
Revises: 20250101_0001
Create Date: 2025-11-09 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '20251109_0006'
down_revision: Union[str, None] = '20250101_0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create conversations table
    op.create_table(
        'conversations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('last_message_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('conversation_metadata', sa.JSON(), nullable=True),
        sa.Column('message_count', sa.Integer(), nullable=False, server_default='0'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_conversations_id', 'conversations', ['id'], unique=False)
    op.create_index('ix_conversations_user_id', 'conversations', ['user_id'], unique=False)
    op.create_index('ix_conversations_created_at', 'conversations', ['created_at'], unique=False)
    op.create_index('ix_conversations_last_message_at', 'conversations', ['last_message_at'], unique=False)
    op.create_index('ix_conversations_is_active', 'conversations', ['is_active'], unique=False)

    # Create composite index for common query patterns
    op.execute('CREATE INDEX IF NOT EXISTS ix_conversations_user_active ON conversations (user_id, is_active, last_message_at DESC)')

    # Create conversation_messages table
    op.create_table(
        'conversation_messages',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('conversation_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('message_type', sa.String(length=20), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('sequence_number', sa.Integer(), nullable=False),
        sa.Column('sources', sa.JSON(), nullable=True),
        sa.Column('chunks_used', sa.JSON(), nullable=True),
        sa.Column('model_used', sa.String(length=100), nullable=True),
        sa.Column('llm_provider', sa.String(length=50), nullable=True),
        sa.Column('tokens_used', sa.Integer(), nullable=True),
        sa.Column('response_time_ms', sa.Integer(), nullable=True),
        sa.Column('rewritten_query', sa.Text(), nullable=True),
        sa.Column('routing_decision', sa.String(length=50), nullable=True),
        sa.Column('template_name', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_conversation_messages_id', 'conversation_messages', ['id'], unique=False)
    op.create_index('ix_conversation_messages_conversation_id', 'conversation_messages', ['conversation_id'], unique=False)
    op.create_index('ix_conversation_messages_user_id', 'conversation_messages', ['user_id'], unique=False)
    op.create_index('ix_conversation_messages_created_at', 'conversation_messages', ['created_at'], unique=False)

    # Create composite index for retrieving messages in conversation order
    op.execute('CREATE INDEX IF NOT EXISTS ix_conversation_messages_conv_seq ON conversation_messages (conversation_id, sequence_number)')

    # Create index for message type filtering
    op.execute('CREATE INDEX IF NOT EXISTS ix_conversation_messages_type ON conversation_messages (message_type)')


def downgrade() -> None:
    # Drop conversation_messages table
    op.execute('DROP INDEX IF EXISTS ix_conversation_messages_type')
    op.execute('DROP INDEX IF EXISTS ix_conversation_messages_conv_seq')
    op.drop_index('ix_conversation_messages_created_at', table_name='conversation_messages')
    op.drop_index('ix_conversation_messages_user_id', table_name='conversation_messages')
    op.drop_index('ix_conversation_messages_conversation_id', table_name='conversation_messages')
    op.drop_index('ix_conversation_messages_id', table_name='conversation_messages')
    op.drop_table('conversation_messages')

    # Drop conversations table
    op.execute('DROP INDEX IF EXISTS ix_conversations_user_active')
    op.drop_index('ix_conversations_is_active', table_name='conversations')
    op.drop_index('ix_conversations_last_message_at', table_name='conversations')
    op.drop_index('ix_conversations_created_at', table_name='conversations')
    op.drop_index('ix_conversations_user_id', table_name='conversations')
    op.drop_index('ix_conversations_id', table_name='conversations')
    op.drop_table('conversations')
