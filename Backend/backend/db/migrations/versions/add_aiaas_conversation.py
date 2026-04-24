"""add_conversation_to_aiaas_requests

Adds a JSONB conversation column to aiaas_requests so users and admins
can exchange comments/replies on a request thread (text-only, no attachments).

Revision ID: add_aiaas_conversation
Revises: add_aiaas_requested_features
Create Date: 2026-04-22 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'add_aiaas_conversation'
down_revision: Union[str, None] = 'add_logs_and_users_columns_smart'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add conversation JSONB column to aiaas_requests table."""
    op.add_column(
        'aiaas_requests',
        sa.Column(
            'conversation',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    """Remove conversation column from aiaas_requests table."""
    op.drop_column('aiaas_requests', 'conversation')
