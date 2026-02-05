"""add_feedback_status_conversation

Revision ID: feedback_status_conv
Revises: ada2c7944c9e
Create Date: 2025-01-27 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'feedback_status_conv'
down_revision: Union[str, None] = 'ada2c7944c9e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add status column with default value
    op.add_column('feedback', sa.Column('status', sa.String(), nullable=False, server_default='Received'))
    
    # Add conversation column (JSONB for PostgreSQL)
    op.add_column('feedback', sa.Column('conversation', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('feedback', 'conversation')
    op.drop_column('feedback', 'status')
