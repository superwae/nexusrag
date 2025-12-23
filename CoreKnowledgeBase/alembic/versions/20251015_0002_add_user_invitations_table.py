"""add_user_invitations_table

Revision ID: 20251015_0002
Revises: 20251013_0001
Create Date: 2025-10-15 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '20251015_0002'
down_revision: Union[str, None] = '20251013_0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create user_invitations table
    op.create_table(
        'user_invitations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(length=100), nullable=False),
        sa.Column('invitation_token', sa.String(length=255), nullable=False),
        sa.Column('invited_by', sa.Integer(), nullable=False),
        sa.Column('status', sa.Enum('pending', 'accepted', 'expired', 'cancelled', name='invitation_status'), nullable=False, server_default='pending'),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['invited_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_user_invitations_id', 'user_invitations', ['id'], unique=False)
    op.create_index('ix_user_invitations_email', 'user_invitations', ['email'], unique=False)
    op.create_index('ix_user_invitations_token', 'user_invitations', ['invitation_token'], unique=True)


def downgrade() -> None:
    # Drop indexes and table
    op.drop_index('ix_user_invitations_token', table_name='user_invitations')
    op.drop_index('ix_user_invitations_email', table_name='user_invitations')
    op.drop_index('ix_user_invitations_id', table_name='user_invitations')
    op.drop_table('user_invitations')
    
    # Drop enum type
    op.execute('DROP TYPE IF EXISTS invitation_status')

