"""Script para limpiar datos de demostración de la base de datos."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.logging_config import setup_logging


async def main():
    """Limpiar datos de demostración."""
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    print("Limpiando datos de demostración...")
    
    async with db_manager._get_session() as session:
        # Delete demo matches (external_id >= 1000)
        await session.execute("DELETE FROM match_simulations WHERE match_id IN (SELECT id FROM matches WHERE external_id >= 1000)")
        await session.execute("DELETE FROM matches WHERE external_id >= 1000")
        await session.commit()
        print("✓ Partidos de demostración eliminados")
    
    await db_manager.close()
    print("✓ Limpieza completada")


if __name__ == '__main__':
    asyncio.run(main())
