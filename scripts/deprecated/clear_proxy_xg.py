"""
Script para limpiar los valores de xG proxy que contaminan el modelo.

Establecemos xG a NULL para forzar que el sistema use solo goles históricos.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.logging_config import setup_logging, get_logger
from sqlalchemy import update
from src.db_models import MatchORM


async def main():
    """Limpiar xG proxy."""
    
    print("\n" + "="*80)
    print("LIMPIAR xG PROXY CONTAMINADO")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    logger = get_logger(__name__)
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        print("1. Estableciendo xG a NULL en todos los partidos...")
        
        async with db_manager._get_session() as session:
            stmt = update(MatchORM).values(
                home_xg=None,
                away_xg=None
            )
            
            result = await session.execute(stmt)
            await session.commit()
            
            print(f"   ✓ Limpiados {result.rowcount} registros\n")
        
        print("="*80)
        print("LIMPIEZA COMPLETADA")
        print("El sistema ahora usará SOLO goles históricos")
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nLimpieza interrumpida por el usuario")
    except Exception as e:
        print(f"\n\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
