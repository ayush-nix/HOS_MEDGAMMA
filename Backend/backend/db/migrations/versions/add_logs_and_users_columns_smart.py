"""Add logs table and users session/security columns (Smart Version)

Revision ID: add_logs_and_users_columns_smart
Revises: add_aiaas_requested_features
Create Date: 2025-04-07 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'add_logs_and_users_columns_smart'
down_revision: Union[str, None] = 'add_aiaas_requested_features'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create logs table and add missing columns to users table."""
    
    # Get database connection and inspector to check existing schema
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    
    # Get existing tables and columns
    existing_tables = inspector.get_table_names()
    existing_user_columns = []
    if 'users' in existing_tables:
        existing_user_columns = [col['name'] for col in inspector.get_columns('users')]
    
    # Create logs table only if it doesn't exist
    if 'logs' not in existing_tables:
        op.create_table('logs',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.String(), nullable=True),
            sa.Column('service_name', sa.String(), nullable=True),
            sa.Column('request', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column('response', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column('execution_time', sa.Float(), nullable=True),
            sa.Column('timestamp', sa.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index('ix_logs_id', 'logs', ['id'], unique=False)
        op.create_index('ix_logs_service_name', 'logs', ['service_name'], unique=False)
        op.create_index('ix_logs_user_id', 'logs', ['user_id'], unique=False)
    else:
        print("Logs table already exists, skipping creation")
        
        # Check if logs table needs schema updates
        existing_log_columns = [col['name'] for col in inspector.get_columns('logs')]
        
        if 'execution_time' not in existing_log_columns:
            op.add_column('logs', sa.Column('execution_time', sa.Float(), nullable=True))
            print("Added execution_time column to logs table")
    
    # Define required user columns
    required_user_columns = {
        'current_session_id': sa.Column('current_session_id', sa.String(), nullable=True, unique=True),
        'last_login_at': sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
        'last_logout_at': sa.Column('last_logout_at', sa.DateTime(timezone=True), nullable=True),
        'last_activity_at': sa.Column('last_activity_at', sa.DateTime(timezone=True), nullable=True),
        'failed_login_attempts': sa.Column('failed_login_attempts', sa.Integer(), nullable=True, server_default='0'),
        'locked_until': sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
        'saml_response': sa.Column('saml_response', sa.Text(), nullable=True)
    }
    
    # Add missing columns to users table
    for column_name, column_def in required_user_columns.items():
        if column_name not in existing_user_columns:
            op.add_column('users', column_def)
            print(f"Added {column_name} column to users table")
        else:
            print(f"Column {column_name} already exists in users table, skipping")


def downgrade() -> None:
    """Remove logs table and users columns."""
    
    # Get database connection and inspector to check existing schema
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    
    # Get existing tables and columns
    existing_tables = inspector.get_table_names()
    existing_user_columns = []
    if 'users' in existing_tables:
        existing_user_columns = [col['name'] for col in inspector.get_columns('users')]
    
    # Remove users columns only if they exist
    columns_to_remove = ['saml_response', 'locked_until', 'failed_login_attempts', 
                        'last_activity_at', 'last_logout_at', 'last_login_at', 'current_session_id']
    
    for column_name in columns_to_remove:
        if column_name in existing_user_columns:
            op.drop_column('users', column_name)
            print(f"Removed {column_name} column from users table")
    
    # Drop logs table only if it exists
    if 'logs' in existing_tables:
        # Drop indexes first
        existing_indexes = [idx['name'] for idx in inspector.get_indexes('logs')]
        
        if 'ix_logs_user_id' in existing_indexes:
            op.drop_index('ix_logs_user_id', table_name='logs')
        if 'ix_logs_service_name' in existing_indexes:
            op.drop_index('ix_logs_service_name', table_name='logs')
        if 'ix_logs_id' in existing_indexes:
            op.drop_index('ix_logs_id', table_name='logs')
        
        op.drop_table('logs')
        print("Dropped logs table")