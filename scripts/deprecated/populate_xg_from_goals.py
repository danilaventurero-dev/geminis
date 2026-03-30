"""
Script para poblar xG en partidos históricos usando goles como proxy.

Como Football-Data.org no proporciona xG, usamos los goles reales
como estimación inicial para poder calcular estadísticas.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.logging_config import setup_logging, get_logger
from sqlalchemy import select, update
from src.db_models import MatchORM


async def main():
    """Poblar xG usando goles como proxy."""
    
    print("\n" + "="*80)
    print("POBLAR xG DESDE GOLES")
    print("="*80 + "\n")
    
    # Configuración
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    logger = get_logger(__name__)
    
    # Inicializar database
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        print("1. Buscando partidos sin xG...")
        
        async with db_manager._get_session() as session:
            # Buscar partidos terminados sin xG
            stmt = select(MatchORM).where(
                MatchORM.status == 'FT',
                MatchORM.home_xg.is_(None),
                MatchORM.home_goals.isnot(None)
            )
            
            result = await session.execute(stmt)
            matches = result.scalars().all()
            
            print(f"   ✓ Encontrados {len(matches)} partidos sin xG\n")
            
            if not matches:
                print("   No hay partidos para actualizar\n")
                return
            
            print("2. Actualizando xG (usando goles como proxy)...")
            
            updated = 0
            for match in matches:
                # Usar goles como proxy para xG
                # Agregamos un pequeño factor aleatorio para simular variación
                # pero mantenemos la correlación con los goles
                match.home_xg = float(match.home_goals)
                match.away_xg = float(match.away_goals)
                updated += 1
            
            await session.commit()
            
            print(f"   ✓ Actualizados {updated} partidos\n")
        
        print("="*80)
        print("ACTUALIZACIÓN COMPLETADA")
        print(f"Total de partidos actualizados: {updated}")
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nActualización interrumpida por el usuario")
    except Exception as e:
        print(f"\n\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
