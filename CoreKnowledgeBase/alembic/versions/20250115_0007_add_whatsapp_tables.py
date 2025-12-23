"""
Add WhatsApp Business Integration Tables

Revision ID: 20250115_0007
Revises: convert_to_uuid
Create Date: 2025-01-15 00:00:00.000000

IMPORTANT: DO NOT APPLY THIS MIGRATION AUTOMATICALLY
====================================================
The connection string will be updated before running this migration.
Do not enable any "auto-migrate on startup" behavior for these new changes.

This migration adds the following tables for WhatsApp Business integration:
- whatsapp_flows: Define conversation flows
- whatsapp_flow_nodes: Nodes/steps within flows
- whatsapp_flow_options: Options/choices at each node
- whatsapp_sessions: Session state for each WhatsApp user
- whatsapp_messages_log: Log of all incoming/outgoing messages
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '20250115_0007'
down_revision: Union[str, None] = 'convert_to_uuid'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create whatsapp_flows table
    op.create_table(
        'whatsapp_flows',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('slug', sa.String(length=255), nullable=False),
        sa.Column('is_default', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('language', sa.String(length=10), nullable=False, server_default='en'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_whatsapp_flows_id', 'whatsapp_flows', ['id'], unique=False)
    op.create_index('ix_whatsapp_flows_slug', 'whatsapp_flows', ['slug'], unique=True)
    op.create_index('ix_whatsapp_flows_is_default', 'whatsapp_flows', ['is_default'], unique=False)
    
    # Create whatsapp_flow_nodes table
    op.create_table(
        'whatsapp_flow_nodes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('flow_id', sa.Integer(), nullable=False),
        sa.Column('key', sa.String(length=255), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=True),
        sa.Column('message_template', sa.Text(), nullable=False),
        sa.Column('is_start', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('node_type', sa.String(length=50), nullable=False),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['flow_id'], ['whatsapp_flows.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_whatsapp_flow_nodes_id', 'whatsapp_flow_nodes', ['id'], unique=False)
    op.create_index('ix_whatsapp_flow_nodes_flow_id', 'whatsapp_flow_nodes', ['flow_id'], unique=False)
    op.create_index('ix_whatsapp_flow_nodes_is_start', 'whatsapp_flow_nodes', ['is_start'], unique=False)
    # Unique constraint: key must be unique per flow
    op.create_index('ix_whatsapp_flow_nodes_flow_key', 'whatsapp_flow_nodes', ['flow_id', 'key'], unique=True)
    
    # Create whatsapp_flow_options table
    op.create_table(
        'whatsapp_flow_options',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('node_id', sa.Integer(), nullable=False),
        sa.Column('label', sa.String(length=255), nullable=False),
        sa.Column('command_key', sa.String(length=255), nullable=False),
        sa.Column('display_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('next_node_id', sa.Integer(), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['node_id'], ['whatsapp_flow_nodes.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['next_node_id'], ['whatsapp_flow_nodes.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_whatsapp_flow_options_id', 'whatsapp_flow_options', ['id'], unique=False)
    op.create_index('ix_whatsapp_flow_options_node_id', 'whatsapp_flow_options', ['node_id'], unique=False)
    
    # Create whatsapp_sessions table
    op.create_table(
        'whatsapp_sessions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('phone_number', sa.String(length=50), nullable=False),
        sa.Column('current_flow_id', sa.Integer(), nullable=True),
        sa.Column('current_node_id', sa.Integer(), nullable=True),
        sa.Column('language', sa.String(length=10), nullable=True),
        sa.Column('context', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('last_activity_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['current_flow_id'], ['whatsapp_flows.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['current_node_id'], ['whatsapp_flow_nodes.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_whatsapp_sessions_id', 'whatsapp_sessions', ['id'], unique=False)
    op.create_index('ix_whatsapp_sessions_phone_number', 'whatsapp_sessions', ['phone_number'], unique=False)
    op.create_index('ix_whatsapp_sessions_current_flow_id', 'whatsapp_sessions', ['current_flow_id'], unique=False)
    op.create_index('ix_whatsapp_sessions_current_node_id', 'whatsapp_sessions', ['current_node_id'], unique=False)
    op.create_index('ix_whatsapp_sessions_last_activity_at', 'whatsapp_sessions', ['last_activity_at'], unique=False)
    
    # Create whatsapp_messages_log table
    op.create_table(
        'whatsapp_messages_log',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('direction', sa.String(length=10), nullable=False),
        sa.Column('phone_number', sa.String(length=50), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=False),
        sa.Column('flow_id', sa.Integer(), nullable=True),
        sa.Column('node_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['flow_id'], ['whatsapp_flows.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['node_id'], ['whatsapp_flow_nodes.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_whatsapp_messages_log_id', 'whatsapp_messages_log', ['id'], unique=False)
    op.create_index('ix_whatsapp_messages_log_direction', 'whatsapp_messages_log', ['direction'], unique=False)
    op.create_index('ix_whatsapp_messages_log_phone_number', 'whatsapp_messages_log', ['phone_number'], unique=False)
    op.create_index('ix_whatsapp_messages_log_flow_id', 'whatsapp_messages_log', ['flow_id'], unique=False)
    op.create_index('ix_whatsapp_messages_log_node_id', 'whatsapp_messages_log', ['node_id'], unique=False)
    op.create_index('ix_whatsapp_messages_log_created_at', 'whatsapp_messages_log', ['created_at'], unique=False)


def downgrade() -> None:
    # Drop whatsapp_messages_log table
    op.drop_index('ix_whatsapp_messages_log_created_at', table_name='whatsapp_messages_log')
    op.drop_index('ix_whatsapp_messages_log_node_id', table_name='whatsapp_messages_log')
    op.drop_index('ix_whatsapp_messages_log_flow_id', table_name='whatsapp_messages_log')
    op.drop_index('ix_whatsapp_messages_log_phone_number', table_name='whatsapp_messages_log')
    op.drop_index('ix_whatsapp_messages_log_direction', table_name='whatsapp_messages_log')
    op.drop_index('ix_whatsapp_messages_log_id', table_name='whatsapp_messages_log')
    op.drop_table('whatsapp_messages_log')
    
    # Drop whatsapp_sessions table
    op.drop_index('ix_whatsapp_sessions_last_activity_at', table_name='whatsapp_sessions')
    op.drop_index('ix_whatsapp_sessions_current_node_id', table_name='whatsapp_sessions')
    op.drop_index('ix_whatsapp_sessions_current_flow_id', table_name='whatsapp_sessions')
    op.drop_index('ix_whatsapp_sessions_phone_number', table_name='whatsapp_sessions')
    op.drop_index('ix_whatsapp_sessions_id', table_name='whatsapp_sessions')
    op.drop_table('whatsapp_sessions')
    
    # Drop whatsapp_flow_options table
    op.drop_index('ix_whatsapp_flow_options_node_id', table_name='whatsapp_flow_options')
    op.drop_index('ix_whatsapp_flow_options_id', table_name='whatsapp_flow_options')
    op.drop_table('whatsapp_flow_options')
    
    # Drop whatsapp_flow_nodes table
    op.drop_index('ix_whatsapp_flow_nodes_flow_key', table_name='whatsapp_flow_nodes')
    op.drop_index('ix_whatsapp_flow_nodes_is_start', table_name='whatsapp_flow_nodes')
    op.drop_index('ix_whatsapp_flow_nodes_flow_id', table_name='whatsapp_flow_nodes')
    op.drop_index('ix_whatsapp_flow_nodes_id', table_name='whatsapp_flow_nodes')
    op.drop_table('whatsapp_flow_nodes')
    
    # Drop whatsapp_flows table
    op.drop_index('ix_whatsapp_flows_is_default', table_name='whatsapp_flows')
    op.drop_index('ix_whatsapp_flows_slug', table_name='whatsapp_flows')
    op.drop_index('ix_whatsapp_flows_id', table_name='whatsapp_flows')
    op.drop_table('whatsapp_flows')

