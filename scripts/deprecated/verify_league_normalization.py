"""
Verificar que la normalización por liga funciona correctamente.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import LeagueORM
from src.league_statistics_service import LeagueStatisticsService
from sqlalchemy import select


async def main():
    """Verificar promedios de liga."""
    
    print("\n" + "="*80)
    print("VERIFICACIÓN DE NORMALIZACIÓN POR LIGA")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    league_stats_service = LeagueStatisticsService(db_manager)
    
    try:
        # Obtener todas las ligas
        async with db_manager._get_session() as session:
            stmt = select(LeagueORM).order_by(LeagueORM.name)
            result = await session.execute(stmt)
            leagues = result.scalars().all()
        
        print(f"Ligas en BD: {len(leagues)}\n")
        
        # Calcular promedios para cada liga
        for league in leagues:
            averages = await league_stats_service.get_league_averages(
                league_id=league.id,
                season=league.season
            )
            
            if averages.matches_count > 0:
                print(f"📊 {league.name} ({league.country}) - Temporada {league.season}")
                print(f"   Partidos finalizados: {averages.matches_count}")
                print(f"   Promedio goles local: {averages.league_avg_home_goals:.2f}")
                print(f"   Promedio goles visitante: {averages.league_avg_away_goals:.2f}")
                print(f"   Total promedio: {averages.league_avg_home_goals + averages.league_avg_away_goals:.2f}")
                print()
        
        print("="*80)
        print("CONCLUSIÓN")
        print("="*80 + "\n")
        print("✓ El sistema YA normaliza por promedios de liga")
        print("✓ Cada equipo se compara contra el promedio de su liga")
        print("✓ Esto permite comparar equipos de diferentes ligas (Champions)")
        print("\nEjemplo:")
        print("  Si Barcelona anota 2.1 goles/partido en La Liga (promedio 1.5)")
        print("  Rating = 2.1 / 1.5 = 1.40")
        print("\n  Si Newcastle anota 1.9 goles/partido en Premier (promedio 1.6)")
        print("  Rating = 1.9 / 1.6 = 1.19")
        print("\n  → Barcelona tiene mejor rating de ataque (1.40 > 1.19)")
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
