"""
Script para verificar qué ligas de La Liga tenemos disponibles.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.logging_config import setup_logging
from sqlalchemy import select
from src.db_models import LeagueORM


async def main():
    config = ConfigurationManager.load()
    setup_logging(
        log_level=config._config.logging.level,
        log_dir="logs",
        max_bytes=config._config.logging.max_file_size_mb * 1024 * 1024
    )
    
    db_manager = DatabaseManager(config._config.database)
    await db_manager.initialize()
    
    print("\n" + "="*100)
    print("LIGAS DE LA LIGA DISPONIBLES EN BASE DE DATOS")
    print("="*100 + "\n")
    
    async with db_manager._get_session() as session:
        # Obtener todas las ligas de La Liga
        stmt = select(LeagueORM).where(
            LeagueORM.name.like('%La Liga%')
        ).order_by(LeagueORM.season)
        
        result = await session.execute(stmt)
        leagues = result.scalars().all()
        
        print(f"Total de temporadas de La Liga: {len(leagues)}\n")
        
        if leagues:
            print(f"{'Season':<10} {'External ID':<15} {'Partidos':<15}")
            print("-"*50)
            
            seasons_data = []
            
            for league in leagues:
                # Contar partidos
                from src.db_models import MatchORM
                count_stmt = select(MatchORM).where(MatchORM.league_id == league.id)
                count_result = await session.execute(count_stmt)
                match_count = len(count_result.scalars().all())
                
                print(f"{league.season:<10} {league.external_id:<15} {match_count:<15}")
                seasons_data.append((league.season, league.external_id, league.id, match_count))
        
        print("\n" + "="*100)
        print("RECOMENDACIÓN")
        print("="*100 + "\n")
        
        # Identificar temporadas sin partidos
        seasons_without_matches = [(s, e, lid) for s, e, lid, c in seasons_data if c == 0]
        seasons_with_matches = [(s, c) for s, e, lid, c in seasons_data if c > 0]
        
        if seasons_with_matches:
            print("Temporadas CON partidos:")
            for season, count in seasons_with_matches:
                print(f"  - Season {season}: {count} partidos")
        
        print()
        
        if seasons_without_matches:
            print(f"Temporadas SIN partidos (disponibles para sincronizar): {len(seasons_without_matches)}")
            print(f"\nPrimeras 5 temporadas disponibles:")
            for season, external_id, league_uuid in seasons_without_matches[:5]:
                print(f"  - Season {season}: external_id={external_id}")
            
            print(f"\nPara sincronizar una temporada histórica, ejecuta:")
            print(f"  py main.py sync-matches --league-id {seasons_without_matches[0][1]} --season {seasons_without_matches[0][0]}")
            print(f"\nNOTA: API-Football tier gratuito puede tener limitaciones en temporadas antiguas.")
    
    await db_manager.close()
    print()


if __name__ == '__main__':
    asyncio.run(main())
