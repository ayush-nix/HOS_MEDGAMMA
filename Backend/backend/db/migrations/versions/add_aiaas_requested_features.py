"""add_requested_features_to_aiaas_requests

Revision ID: add_aiaas_requested_features
Revises: feedback_status_conv
Create Date: 2026-03-04 14:24:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'add_aiaas_requested_features'
down_revision: Union[str, None] = 'feedback_status_conv'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add requested_features column to aiaas_requests table."""
    op.add_column('aiaas_requests', sa.Column('requested_features', sa.JSON(), nullable=True))


def downgrade() -> None:
    """Remove requested_features column from aiaas_requests table."""
    op.drop_column('aiaas_requests', 'requested_features')
