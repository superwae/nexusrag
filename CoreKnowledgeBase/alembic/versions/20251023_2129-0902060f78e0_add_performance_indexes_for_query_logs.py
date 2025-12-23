"""add_performance_indexes_for_query_logs

Revision ID: 0902060f78e0
Revises: 236c8b3b88e5
Create Date: 2025-10-23 21:29:16.448437

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0902060f78e0'
down_revision: Union[str, None] = '236c8b3b88e5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add composite index for common query patterns
    op.create_index('ix_query_logs_user_created', 'query_logs', ['user_id', 'created_at'])
    
    # Add index for question_type filtering
    op.create_index('ix_query_logs_question_type_created', 'query_logs', ['question_type', 'created_at'])
    
    # Add index for template responses
    op.create_index('ix_query_logs_template_created', 'query_logs', ['is_template_response', 'created_at'])
    
    # Note: Text fields (question, answer) are too large for regular indexes
    # For text search, consider using GIN indexes with pg_trgm extension:
    # op.execute('CREATE INDEX CONCURRENTLY ix_query_logs_question_gin ON query_logs USING gin (question gin_trgm_ops)')
    # op.execute('CREATE INDEX CONCURRENTLY ix_query_logs_answer_gin ON query_logs USING gin (answer gin_trgm_ops)')


def downgrade() -> None:
    # Drop the indexes
    op.drop_index('ix_query_logs_user_created', table_name='query_logs')
    op.drop_index('ix_query_logs_question_type_created', table_name='query_logs')
    op.drop_index('ix_query_logs_template_created', table_name='query_logs')

