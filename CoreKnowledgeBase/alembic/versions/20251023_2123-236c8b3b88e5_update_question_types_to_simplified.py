"""update_question_types_to_simplified

Revision ID: 236c8b3b88e5
Revises: 20251021_0005
Create Date: 2025-10-23 21:23:07.100933

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '236c8b3b88e5'
down_revision: Union[str, None] = '20251021_0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

