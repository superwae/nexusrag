"""add_gin_indexes_for_text_search

Revision ID: 20250101_0001
Revises: 0902060f78e0
Create Date: 2025-01-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '20250101_0001'
down_revision: Union[str, None] = '0902060f78e0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Azure PostgreSQL doesn't support pg_trgm extension by default
    # Create only the most important indexes that will fit within size limits
    
    # Create composite index for common admin query patterns
    op.execute('CREATE INDEX IF NOT EXISTS ix_query_logs_admin_performance ON query_logs (user_id, created_at, question_type, is_template_response)')
    
    # Create index for timing fields (used in sorting)
    op.execute('CREATE INDEX IF NOT EXISTS ix_query_logs_timing ON query_logs (time_total_ms, time_classification_ms, time_retrieval_ms, time_llm_response_ms)')
    
    # Create partial index on first 100 characters of question for text search
    op.execute('CREATE INDEX IF NOT EXISTS ix_query_logs_question_prefix ON query_logs (LEFT(question, 100))')
    
    # Create index for common filtering patterns
    op.execute('CREATE INDEX IF NOT EXISTS ix_query_logs_question_type_timing ON query_logs (question_type, time_total_ms)')


def downgrade() -> None:
    # Drop the indexes
    op.execute('DROP INDEX IF EXISTS ix_query_logs_question_type_timing')
    op.execute('DROP INDEX IF EXISTS ix_query_logs_question_prefix')
    op.execute('DROP INDEX IF EXISTS ix_query_logs_timing')
    op.execute('DROP INDEX IF EXISTS ix_query_logs_admin_performance')
