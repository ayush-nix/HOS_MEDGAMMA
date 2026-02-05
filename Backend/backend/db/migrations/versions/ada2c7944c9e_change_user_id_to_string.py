"""change_user_id_to_string

Revision ID: ada2c7944c9e
Revises: bce74dd99ddd
Create Date: 2025-11-26 03:12:41.624325

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ada2c7944c9e'
down_revision: Union[str, None] = 'bce74dd99ddd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Drop primary key constraint
    op.drop_constraint('users_pkey', 'users', type_='primary')
    
    # Change id column from INTEGER to VARCHAR
    # First, convert existing integer IDs to strings if any data exists
    op.execute("""
        ALTER TABLE users 
        ALTER COLUMN id TYPE VARCHAR USING id::text
    """)
    
    # Drop old columns that are no longer needed
    op.drop_column('users', 'email')
    op.drop_column('users', 'first_name')
    op.drop_column('users', 'last_name')
    
    # Drop the email index if it exists
    op.drop_index('ix_users_email', table_name='users', if_exists=True)
    
    # Re-add primary key constraint
    op.create_primary_key('users_pkey', 'users', ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    # Drop primary key constraint
    op.drop_constraint('users_pkey', 'users', type_='primary')
    
    # Add back the old columns
    op.add_column('users', sa.Column('email', sa.String(), nullable=False, server_default=''))
    op.add_column('users', sa.Column('first_name', sa.String(), nullable=False, server_default=''))
    op.add_column('users', sa.Column('last_name', sa.String(), nullable=False, server_default=''))
    
    # Change id column back from VARCHAR to INTEGER
    # Note: This will fail if there are non-numeric string IDs
    op.execute("""
        ALTER TABLE users 
        ALTER COLUMN id TYPE INTEGER USING CASE 
            WHEN id ~ '^[0-9]+$' THEN id::integer 
            ELSE 0 
        END
    """)
    
    # Re-add primary key constraint
    op.create_primary_key('users_pkey', 'users', ['id'])
    
    # Re-add email index
    op.create_index('ix_users_email', 'users', ['email'], unique=True)
