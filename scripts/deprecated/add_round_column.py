"""
Migration script to add 'round' column to matches table.

This script adds the round (matchday/jornada) column to the existing matches table.
"""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database_manager import DatabaseManager
from src.configuration_manager import ConfigurationManager
from src.logging_config import setup_logging, get_logger


async def main():
    """Add round column to matches table."""
    try:
        # Load configuration
        config = ConfigurationManager.load()
        
        # Setup logging
        setup_logging(
            log_level=config.logging.level,
            log_dir="logs",
            max_bytes=config.logging.max_file_size_mb * 1024 * 1024
        )
        
        logger = get_logger(__name__)
        
        # Initialize database
        db_manager = DatabaseManager(config.database)
        await db_manager.initialize()
        
        logger.info("Adding 'round' column to matches table...")
        
        # Add column using raw SQL
        async with db_manager._get_session() as session:
            # Check if column already exists
            check_sql = """
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name='matches' AND column_name='round';
            """
            result = await session.execute(check_sql)
            exists = result.scalar_one_or_none()
            
            if exists:
                print("✓ Column 'round' already exists in matches table")
                logger.info("Column 'round' already exists")
            else:
                # Add the column
                alter_sql = """
                ALTER TABLE matches 
                ADD COLUMN round INTEGER NULL;
                """
                await session.execute(alter_sql)
                
                # Add index
                index_sql = """
                CREATE INDEX IF NOT EXISTS idx_matches_round ON matches(round);
                """
                await session.execute(index_sql)
                
                await session.commit()
                
                print("✓ Column 'round' added successfully to matches table")
                print("✓ Index 'idx_matches_round' created")
                logger.info("Column 'round' and index added successfully")
        
        await db_manager.close()
        
    except Exception as e:
        print(f"✗ Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    asyncio.run(main())
