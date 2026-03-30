"""
Script para sincronizar temporadas históricas completas de La Liga.

Este script sincroniza partidos de temporadas anteriores sin filtro de fecha.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.api_client import APIClient
from src.data_mapper import DataMapper
from src.database_manager import DatabaseManager
from src.logging_config import setup_logging


async def sync_season(api_client: APIClient, db_manager: DatabaseManager, 
                      data_mapper: DataMapper, league_id: int, season: int):
    """Sync a complete season without date filters."""
    
    print(f"\nSincronizando temporada {season}...")
    
    try:
        # Fetch fixtures without date filter
        response = await api_client.get_fixtures(league_id, season)
        
        # Extract fixtures from APIResponse
        fixtures = response.data if hasattr(response, 'data') else []
        
        if not fixtures:
            print(f"  ✗ Sin datos disponibles para temporada {season}")
            print(f"    (API tier gratuito puede no tener acceso a temporadas antiguas)")
            return 0
        
        print(f"  Obtenidos {len(fixtures)} partidos de la API")
        
        # Map to domain models
        matches = []
        for fixture in fixtures:
            try:
                match = data_mapper.map_fixture_to_match(fixture)
                if match:
                    matches.append(match)
            except Exception as e:
                print(f"  ⚠️  Error mapeando partido: {e}")
                continue
        
        if not matches:
            print(f"  ✗ No se pudieron mapear partidos")
            return 0
        
        # Save to database
        saved_count = await db_manager.save_matches(matches)
        
        print(f"  ✓ Guardados {saved_count} partidos en base de datos")
        
        # Count by status
        statuses = {}
        for match in matches:
            statuses[match.status] = statuses.get(match.status, 0) + 1
        
        print(f"    Estados: {statuses}")
        
        return saved_count
        
    except Exception as e:
        print(f"  ✗ Error: {e}")
        return 0


async def main():
    # Seasons to sync (most recent first)
    seasons_to_sync = [2023, 2022, 2021]
    league_id = 140  # La Liga
    
    print("\n" + "="*100)
    print("SINCRONIZACIÓN DE TEMPORADAS HISTÓRICAS - LA LIGA")
    print("="*100)
    print(f"\nTemporadas a sincronizar: {seasons_to_sync}")
    print(f"Liga ID: {league_id}\n")
    
    # Initialize services
    config = ConfigurationManager.load()
    setup_logging(
        log_level=config._config.logging.level,
        log_dir="logs",
        max_bytes=config._config.logging.max_file_size_mb * 1024 * 1024
    )
    
    api_client = APIClient(config._config.api)
    data_mapper = DataMapper()
    db_manager = DatabaseManager(config._config.database)
    
    await db_manager.initialize()
    await db_manager.create_tables()
    
    # Sync each season
    total_saved = 0
    
    for season in seasons_to_sync:
        saved = await sync_season(api_client, db_manager, data_mapper, league_id, season)
        total_saved += saved
        
        # Small delay between seasons to respect rate limits
        await asyncio.sleep(1)
    
    # Cleanup
    await api_client.close()
    await db_manager.close()
    
    # Summary
    print("\n" + "="*100)
    print("RESUMEN")
    print("="*100)
    print(f"\nTotal de partidos sincronizados: {total_saved}")
    print(f"Temporadas procesadas: {len(seasons_to_sync)}")
    
    if total_saved > 0:
        print(f"\n✓ Sincronización completada exitosamente")
        print(f"\nAhora tienes más datos para validar el modelo.")
        print(f"Ejecuta el backtest nuevamente:")
        print(f"  py scripts/backtest_full_season.py")
    else:
        print(f"\n⚠️  No se pudieron sincronizar datos históricos")
        print(f"\nPosibles causas:")
        print(f"  1. API-Football tier gratuito no permite acceso a temporadas antiguas")
        print(f"  2. Se requiere upgrade a plan de pago")
        print(f"  3. Límite de rate limit alcanzado")
    
    print()


if __name__ == '__main__':
    asyncio.run(main())
