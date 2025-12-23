"""add_classification_llm_fields

Revision ID: 20251021_0005
Revises: 20251021_0004
Create Date: 2025-10-21 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '20251021_0005'
down_revision: Union[str, None] = '20251021_0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add classification LLM tracking fields
    op.add_column('query_logs', sa.Column('classification_llm_provider', sa.String(length=50), nullable=True))
    op.add_column('query_logs', sa.Column('classification_llm_model', sa.String(length=100), nullable=True))


def downgrade() -> None:
    # Remove classification LLM tracking fields
    op.drop_column('query_logs', 'classification_llm_model')
    op.drop_column('query_logs', 'classification_llm_provider')

