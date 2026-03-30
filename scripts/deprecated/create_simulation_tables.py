"""
Script to create match_simulations table in the database.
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
    """Create database tables."""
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
        
        # Create tables
        logger.info("Creating database tables...")
        await db_manager.create_tables()
        logger.info("Database tables created successfully")
        
        print("✓ Database tables created successfully")
        
        await db_manager.close()
        
    except Exception as e:
        print(f"✗ Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    asyncio.run(main())
