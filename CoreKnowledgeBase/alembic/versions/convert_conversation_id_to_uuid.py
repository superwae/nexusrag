"""Convert conversation_id to UUID

Revision ID: convert_to_uuid
Revises: 20251109_0006
Create Date: 2025-11-10

This migration converts conversation.id and conversation_messages.conversation_id 
from INTEGER to UUID for better scalability and security.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'convert_to_uuid'
down_revision = '20251109_0006'  # Chain from the conversation tables migration
branch_labels = None
depends_on = None


def upgrade():
    """
    Convert conversation_id from INTEGER to UUID
    
    Steps:
    1. Add new UUID column to conversations table
    2. Generate UUIDs for existing rows
    3. Add new UUID column to conversation_messages table
    4. Copy UUID values from conversations to messages
    5. Drop old foreign key constraint
    6. Drop old INTEGER columns
    7. Rename new UUID columns
    8. Add new foreign key constraint
    9. Recreate indexes
    """
    
    # Step 1: Add temporary UUID column to conversations
    op.add_column('conversations', 
                  sa.Column('id_uuid', postgresql.UUID(as_uuid=True), nullable=True))
    
    # Step 2: Generate UUIDs for all existing conversations
    op.execute("""
        UPDATE conversations 
        SET id_uuid = gen_random_uuid()
    """)
    
    # Make the new column NOT NULL
    op.alter_column('conversations', 'id_uuid', nullable=False)
    
    # Step 3: Add temporary UUID column to conversation_messages
    op.add_column('conversation_messages',
                  sa.Column('conversation_id_uuid', postgresql.UUID(as_uuid=True), nullable=True))
    
    # Step 4: Copy UUID values from conversations to messages
    op.execute("""
        UPDATE conversation_messages cm
        SET conversation_id_uuid = c.id_uuid
        FROM conversations c
        WHERE cm.conversation_id = c.id
    """)
    
    # Make the new column NOT NULL
    op.alter_column('conversation_messages', 'conversation_id_uuid', nullable=False)
    
    # Step 5: Drop old foreign key constraint
    op.drop_constraint('conversation_messages_conversation_id_fkey', 
                       'conversation_messages', type_='foreignkey')
    
    # Step 6: Drop old indexes
    op.drop_index('ix_conversations_id', table_name='conversations')
    op.drop_index('ix_conversation_messages_conversation_id', table_name='conversation_messages')
    
    # Step 7: Drop old INTEGER columns
    op.drop_column('conversation_messages', 'conversation_id')
    op.drop_column('conversations', 'id')
    
    # Step 8: Rename new UUID columns to original names
    op.alter_column('conversations', 'id_uuid', new_column_name='id')
    op.alter_column('conversation_messages', 'conversation_id_uuid', new_column_name='conversation_id')
    
    # Step 9: Add new primary key constraint on conversations.id
    op.create_primary_key('conversations_pkey', 'conversations', ['id'])
    
    # Step 10: Add new foreign key constraint
    op.create_foreign_key('conversation_messages_conversation_id_fkey',
                          'conversation_messages', 'conversations',
                          ['conversation_id'], ['id'],
                          ondelete='CASCADE')
    
    # Step 11: Recreate indexes
    op.create_index('ix_conversations_id', 'conversations', ['id'])
    op.create_index('ix_conversation_messages_conversation_id', 'conversation_messages', ['conversation_id'])
    
    print("✅ Successfully converted conversation_id from INTEGER to UUID")


def downgrade():
    """
    Revert UUID back to INTEGER
    
    WARNING: This will fail if you have more conversations than max INTEGER value
    or if your application code expects UUIDs.
    """
    
    # Add temporary INTEGER column to conversations
    op.add_column('conversations',
                  sa.Column('id_int', sa.Integer(), nullable=True))
    
    # Generate sequential integers for conversations
    op.execute("""
        UPDATE conversations
        SET id_int = row_number() OVER (ORDER BY created_at)
    """)
    
    op.alter_column('conversations', 'id_int', nullable=False)
    
    # Add temporary INTEGER column to conversation_messages
    op.add_column('conversation_messages',
                  sa.Column('conversation_id_int', sa.Integer(), nullable=True))
    
    # Copy INTEGER values
    op.execute("""
        UPDATE conversation_messages cm
        SET conversation_id_int = c.id_int
        FROM conversations c
        WHERE cm.conversation_id = c.id
    """)
    
    op.alter_column('conversation_messages', 'conversation_id_int', nullable=False)
    
    # Drop foreign key
    op.drop_constraint('conversation_messages_conversation_id_fkey',
                       'conversation_messages', type_='foreignkey')
    
    # Drop indexes
    op.drop_index('ix_conversations_id', table_name='conversations')
    op.drop_index('ix_conversation_messages_conversation_id', table_name='conversation_messages')
    
    # Drop UUID columns
    op.drop_column('conversation_messages', 'conversation_id')
    op.drop_column('conversations', 'id')
    
    # Rename INTEGER columns
    op.alter_column('conversations', 'id_int', new_column_name='id')
    op.alter_column('conversation_messages', 'conversation_id_int', new_column_name='conversation_id')
    
    # Recreate primary key
    op.create_primary_key('conversations_pkey', 'conversations', ['id'])
    
    # Recreate foreign key
    op.create_foreign_key('conversation_messages_conversation_id_fkey',
                          'conversation_messages', 'conversations',
                          ['conversation_id'], ['id'],
                          ondelete='CASCADE')
    
    # Recreate indexes
    op.create_index('ix_conversations_id', 'conversations', ['id'])
    op.create_index('ix_conversation_messages_conversation_id', 'conversation_messages', ['conversation_id'])
    
    print("⚠️  Reverted conversation_id from UUID to INTEGER")
