"""fix_logs_table_schema

Placeholder revision — the schema changes for logs/users columns were applied
by the original add_logs_and_users_columns migration directly. This file exists
solely so Alembic can resolve the revision chain from add_aiaas_requested_features.

Revision ID: add_logs_and_users_columns
Revises: add_aiaas_requested_features
Create Date: 2025-04-07 14:00:00.000000

"""
from typing import Sequence, Union

# revision identifiers, used by Alembic.
revision: str = 'add_logs_and_users_columns'
down_revision: Union[str, None] = 'add_aiaas_requested_features'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
