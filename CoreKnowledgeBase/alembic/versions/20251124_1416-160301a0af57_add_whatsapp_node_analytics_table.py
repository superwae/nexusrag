"""Add whatsapp node analytics table

Revision ID: 160301a0af57
Revises: 20250115_0007
Create Date: 2025-11-24 14:16:40.456000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '160301a0af57'
down_revision: Union[str, None] = '20250115_0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create whatsapp_node_analytics table and supporting indexes."""
    op.create_table(
        'whatsapp_node_analytics',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('flow_id', sa.Integer(), nullable=False),
        sa.Column('node_id', sa.Integer(), nullable=False),
        sa.Column('total_entries', sa.Integer(), nullable=False, server_default="0"),
        sa.Column('total_completions', sa.Integer(), nullable=False, server_default="0"),
        sa.Column('total_back_navigations', sa.Integer(), nullable=False, server_default="0"),
        sa.Column('total_rag_questions', sa.Integer(), nullable=False, server_default="0"),
        sa.Column('total_errors', sa.Integer(), nullable=False, server_default="0"),
        sa.Column('last_entry_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_exit_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['flow_id'], ['whatsapp_flows.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['node_id'], ['whatsapp_flow_nodes.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('flow_id', 'node_id', name='uq_whatsapp_node_analytics_flow_node')
    )
    op.create_index(op.f('ix_whatsapp_node_analytics_id'), 'whatsapp_node_analytics', ['id'], unique=False)
    op.create_index(op.f('ix_whatsapp_node_analytics_flow_id'), 'whatsapp_node_analytics', ['flow_id'], unique=False)
    op.create_index(op.f('ix_whatsapp_node_analytics_node_id'), 'whatsapp_node_analytics', ['node_id'], unique=False)


def downgrade() -> None:
    """Drop whatsapp_node_analytics table and indexes."""
    op.drop_index(op.f('ix_whatsapp_node_analytics_node_id'), table_name='whatsapp_node_analytics')
    op.drop_index(op.f('ix_whatsapp_node_analytics_flow_id'), table_name='whatsapp_node_analytics')
    op.drop_index(op.f('ix_whatsapp_node_analytics_id'), table_name='whatsapp_node_analytics')
    op.drop_table('whatsapp_node_analytics')
