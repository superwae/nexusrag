"""Add whatsapp processed messages table

Revision ID: 8c4d49cc1c7a
Revises: 160301a0af57
Create Date: 2025-11-26 12:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8c4d49cc1c7a'
down_revision: Union[str, None] = '160301a0af57'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create whatsapp_processed_messages table for persistent dedupe."""
    op.create_table(
        'whatsapp_processed_messages',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('phone_number', sa.String(length=50), nullable=False),
        sa.Column('message_id', sa.String(length=255), nullable=False),
        sa.Column('first_seen_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('message_id', name='uq_whatsapp_processed_message_id')
    )
    op.create_index(op.f('ix_whatsapp_processed_messages_id'), 'whatsapp_processed_messages', ['id'], unique=False)
    op.create_index(op.f('ix_whatsapp_processed_messages_phone_number'), 'whatsapp_processed_messages', ['phone_number'], unique=False)
    op.create_index(op.f('ix_whatsapp_processed_messages_message_id'), 'whatsapp_processed_messages', ['message_id'], unique=True)
    op.create_index(op.f('ix_whatsapp_processed_messages_first_seen_at'), 'whatsapp_processed_messages', ['first_seen_at'], unique=False)


def downgrade() -> None:
    """Drop whatsapp_processed_messages table."""
    op.drop_index(op.f('ix_whatsapp_processed_messages_first_seen_at'), table_name='whatsapp_processed_messages')
    op.drop_index(op.f('ix_whatsapp_processed_messages_message_id'), table_name='whatsapp_processed_messages')
    op.drop_index(op.f('ix_whatsapp_processed_messages_phone_number'), table_name='whatsapp_processed_messages')
    op.drop_index(op.f('ix_whatsapp_processed_messages_id'), table_name='whatsapp_processed_messages')
    op.drop_table('whatsapp_processed_messages')

