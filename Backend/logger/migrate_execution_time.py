"""
Migration script to add execution_time column to logs table if it doesn't exist.
Run this inside the logger container or against the database directly.
"""
import asyncio
import asyncpg
import os


async def migrate():
    # Get database URL from environment or use default
    db_url = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://user:password@db:5432/logsdb"
    )
    
    # Convert SQLAlchemy URL format to asyncpg format
    db_url = db_url.replace("postgresql+asyncpg://", "postgresql://")
    
    conn = await asyncpg.connect(db_url)
    
    try:
        # Check if execution_time column exists
        result = await conn.fetchval("""
            SELECT COUNT(*) 
            FROM information_schema.columns 
            WHERE table_name = 'logs' 
            AND column_name = 'execution_time'
        """)
        
        if result == 0:
            print("Adding execution_time column to logs table...")
            await conn.execute("""
                ALTER TABLE logs 
                ADD COLUMN execution_time FLOAT NULL
            """)
            print("✓ execution_time column added successfully!")
        else:
            print("✓ execution_time column already exists in logs table")
            
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(migrate())
