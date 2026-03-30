"""
Agregar columna goal_line a la tabla matches para indicar qué línea se usa (2.5, 3.5, etc.)
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager


async def main():
    """Agregar columna goal_line."""
    
    print("\n" + "="*80)
    print("AGREGAR COLUMNA GOAL_LINE A MATCHES")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        async with db_manager._engine.begin() as conn:
            # Agregar columna goal_line (default 2.5)
            from sqlalchemy import text
            await conn.execute(text("""
                ALTER TABLE matches 
                ADD COLUMN IF NOT EXISTS goal_line NUMERIC(3,1) DEFAULT 2.5
            """))
            
            print("✓ Columna goal_line agregada")
            print("  Default: 2.5")
            print("  Valores posibles: 0.5, 1.5, 2.5, 3.5, 4.5, etc.\n")
        
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
