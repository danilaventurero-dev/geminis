"""
Script para verificar qué datos históricos tenemos disponibles.
"""

import asyncio
import sys
from pathlib import Path
from collections import defaultdict

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.logging_config import setup_logging
from sqlalchemy import select, func
from src.db_models import LeagueORM, MatchORM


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
    print("INVENTARIO DE DATOS DISPONIBLES")
    print("="*100 + "\n")
    
    async with db_manager._get_session() as session:
        # Obtener todas las ligas
        stmt = select(LeagueORM).order_by(LeagueORM.name, LeagueORM.season)
        result = await session.execute(stmt)
        leagues = result.scalars().all()
        
        print(f"Total de ligas registradas: {len(leagues)}\n")
        
        # Agrupar por liga
        leagues_by_name = defaultdict(list)
        for league in leagues:
            leagues_by_name[league.name].append(league)
        
        print("Ligas disponibles:")
        print("-"*100)
        
        for league_name in sorted(leagues_by_name.keys()):
            league_seasons = leagues_by_name[league_name]
            print(f"\n{league_name}:")
            
            for league in sorted(league_seasons, key=lambda x: x.season):
                # Contar partidos por estado
                match_stmt = select(
                    MatchORM.status,
                    func.count(MatchORM.id)
                ).where(
                    MatchORM.league_id == league.id
                ).group_by(MatchORM.status)
                
                match_result = await session.execute(match_stmt)
                status_counts = dict(match_result.all())
                
                total_matches = sum(status_counts.values())
                finished_matches = status_counts.get('FT', 0)
                
                if total_matches > 0:
                    print(f"  Season {league.season}: {total_matches} partidos totales, {finished_matches} finalizados (FT)")
                    if len(status_counts) > 1:
                        other_status = {k: v for k, v in status_counts.items() if k != 'FT'}
                        print(f"    Otros estados: {other_status}")
                else:
                    print(f"  Season {league.season}: Sin partidos")
        
        # Resumen global
        print("\n" + "="*100)
        print("RESUMEN GLOBAL")
        print("="*100 + "\n")
        
        total_stmt = select(func.count(MatchORM.id))
        total_result = await session.execute(total_stmt)
        total_all = total_result.scalar()
        
        finished_stmt = select(func.count(MatchORM.id)).where(MatchORM.status == 'FT')
        finished_result = await session.execute(finished_stmt)
        total_finished = finished_result.scalar()
        
        print(f"Total de partidos en DB: {total_all}")
        print(f"Partidos finalizados (FT): {total_finished}")
        print(f"Otros estados: {total_all - total_finished}")
        
        # Análisis específico de La Liga
        print("\n" + "="*100)
        print("ANÁLISIS DETALLADO - LA LIGA")
        print("="*100 + "\n")
        
        laliga_stmt = select(LeagueORM).where(
            LeagueORM.name.like('%La Liga%')
        ).order_by(LeagueORM.season)
        
        laliga_result = await session.execute(laliga_stmt)
        laliga_leagues = laliga_result.scalars().all()
        
        for league in laliga_leagues:
            print(f"\nLa Liga - Season {league.season}")
            print(f"  League ID: {league.id}")
            print(f"  API League ID: {league.api_league_id}")
            
            # Partidos por jornada
            round_stmt = select(
                MatchORM.round,
                func.count(MatchORM.id).label('count'),
                func.sum(func.cast(MatchORM.status == 'FT', func.Integer())).label('finished')
            ).where(
                MatchORM.league_id == league.id
            ).group_by(MatchORM.round).order_by(MatchORM.round)
            
            round_result = await session.execute(round_stmt)
            rounds = round_result.all()
            
            if rounds:
                print(f"  Jornadas: {len(rounds)}")
                print(f"  Rango: Jornada {rounds[0].round} a {rounds[-1].round}")
                
                total_matches = sum(r.count for r in rounds)
                total_finished = sum(r.finished or 0 for r in rounds)
                print(f"  Total partidos: {total_matches}")
                print(f"  Finalizados: {total_finished}")
                
                # Mostrar primeras y últimas jornadas
                print(f"\n  Primeras 3 jornadas:")
                for r in rounds[:3]:
                    print(f"    Jornada {r.round}: {r.finished}/{r.count} finalizados")
                
                if len(rounds) > 6:
                    print(f"  ...")
                    print(f"  Últimas 3 jornadas:")
                    for r in rounds[-3:]:
                        print(f"    Jornada {r.round}: {r.finished}/{r.count} finalizados")
            else:
                print(f"  Sin partidos")
    
    await db_manager.close()
    print()


if __name__ == '__main__':
    asyncio.run(main())
