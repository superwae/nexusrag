"""add_logging_tables

Revision ID: 20251021_0004
Revises: 20251016_0003
Create Date: 2025-10-21 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '20251021_0004'
down_revision: Union[str, None] = '20251016_0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create query_logs table - Most important for tracking Q&A
    op.create_table(
        'query_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('answer', sa.Text(), nullable=False),
        sa.Column('question_type', sa.String(length=50), nullable=True),  # 'general', 'specific', 'template', etc.
        sa.Column('is_template_response', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('template_name', sa.String(length=255), nullable=True),
        sa.Column('chunks_used', sa.JSON(), nullable=True),  # Array of chunks with metadata
        sa.Column('sources', sa.JSON(), nullable=True),  # Array of sources with similarity scores
        sa.Column('top_k', sa.Integer(), nullable=True),  # Number of chunks retrieved
        # Detailed timing breakdown
        sa.Column('time_classification_ms', sa.Integer(), nullable=True),  # Time to classify question type
        sa.Column('time_retrieval_ms', sa.Integer(), nullable=True),  # Time to retrieve chunks or load template
        sa.Column('time_llm_response_ms', sa.Integer(), nullable=True),  # Time for LLM to generate response
        sa.Column('time_total_ms', sa.Integer(), nullable=True),  # Total response time
        sa.Column('llm_provider', sa.String(length=50), nullable=True),  # 'openai', 'gemini', etc.
        sa.Column('model_used', sa.String(length=100), nullable=True),  # 'gpt-4', 'gemini-pro', etc.
        sa.Column('vector_db_used', sa.String(length=50), nullable=True),  # 'pinecone', 'qdrant', 'azure'
        sa.Column('error_message', sa.Text(), nullable=True),  # If query failed
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.String(length=500), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_query_logs_id', 'query_logs', ['id'], unique=False)
    op.create_index('ix_query_logs_user_id', 'query_logs', ['user_id'], unique=False)
    op.create_index('ix_query_logs_created_at', 'query_logs', ['created_at'], unique=False)
    op.create_index('ix_query_logs_question_type', 'query_logs', ['question_type'], unique=False)

    # Create activity_logs table - Generic table for all other activities
    op.create_table(
        'activity_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),  # Nullable for system-triggered actions
        sa.Column('activity_type', sa.String(length=50), nullable=False),  # 'invitation_created', 'invitation_accepted', 'file_upload', 'notion_sync', 'database_switch', 'index_clear', 'login', 'logout', etc.
        sa.Column('activity_category', sa.String(length=50), nullable=False),  # 'invitation', 'ingestion', 'system', 'auth'
        sa.Column('description', sa.Text(), nullable=False),  # Human-readable description
        sa.Column('status', sa.String(length=50), nullable=False),  # 'success', 'failed', 'in_progress'
        sa.Column('target', sa.String(length=255), nullable=True),  # What was affected (email, filename, database name, etc.)
        sa.Column('extra_metadata', sa.JSON(), nullable=True),  # All activity-specific data goes here (renamed from 'metadata' to avoid SQLAlchemy conflict)
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.String(length=500), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_activity_logs_id', 'activity_logs', ['id'], unique=False)
    op.create_index('ix_activity_logs_user_id', 'activity_logs', ['user_id'], unique=False)
    op.create_index('ix_activity_logs_created_at', 'activity_logs', ['created_at'], unique=False)
    op.create_index('ix_activity_logs_activity_type', 'activity_logs', ['activity_type'], unique=False)
    op.create_index('ix_activity_logs_activity_category', 'activity_logs', ['activity_category'], unique=False)
    op.create_index('ix_activity_logs_status', 'activity_logs', ['status'], unique=False)


def downgrade() -> None:
    # Drop activity_logs table
    op.drop_index('ix_activity_logs_status', table_name='activity_logs')
    op.drop_index('ix_activity_logs_activity_category', table_name='activity_logs')
    op.drop_index('ix_activity_logs_activity_type', table_name='activity_logs')
    op.drop_index('ix_activity_logs_created_at', table_name='activity_logs')
    op.drop_index('ix_activity_logs_user_id', table_name='activity_logs')
    op.drop_index('ix_activity_logs_id', table_name='activity_logs')
    op.drop_table('activity_logs')

    # Drop query_logs table
    op.drop_index('ix_query_logs_question_type', table_name='query_logs')
    op.drop_index('ix_query_logs_created_at', table_name='query_logs')
    op.drop_index('ix_query_logs_user_id', table_name='query_logs')
    op.drop_index('ix_query_logs_id', table_name='query_logs')
    op.drop_table('query_logs')

