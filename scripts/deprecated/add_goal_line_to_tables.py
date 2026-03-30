"""
Agregar columna goal_line a value_bets y match_predictions.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from sqlalchemy import text


async def main():
    """Agregar columnas goal_line."""
    
    print("\n" + "="*80)
    print("AGREGAR GOAL_LINE A TABLAS")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        async with db_manager._engine.begin() as conn:
            # Agregar a value_bets
            await conn.execute(text("""
                ALTER TABLE value_bets 
                ADD COLUMN IF NOT EXISTS goal_line NUMERIC(3,1)
            """))
            print("✓ Columna goal_line agregada a value_bets")
            
            # Agregar a match_predictions
            await conn.execute(text("""
                ALTER TABLE match_predictions 
                ADD COLUMN IF NOT EXISTS goal_line NUMERIC(3,1) DEFAULT 2.5
            """))
            print("✓ Columna goal_line agregada a match_predictions")
            
        print("\n" + "="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
