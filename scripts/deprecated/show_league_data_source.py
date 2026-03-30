"""
Mostrar de dónde salen los promedios de liga.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import LeagueORM, MatchORM
from sqlalchemy import select, and_, func


async def main():
    """Mostrar datos de origen de promedios."""
    
    print("\n" + "="*80)
    print("ORIGEN DE LOS PROMEDIOS DE LIGA")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        # Ligas principales
        league_names = [
            'La Liga',
            'Premier League', 
            'Bundesliga',
            'Serie A',
            'UEFA Champions League'
        ]
        
        for league_name in league_names:
            async with db_manager._get_session() as session:
                # Buscar liga temporada 2025
                league_stmt = select(LeagueORM).where(
                    and_(
                        LeagueORM.name == league_name,
                        LeagueORM.season == 2025
                    )
                ).limit(1)
                league_result = await session.execute(league_stmt)
                league = league_result.scalar_one_or_none()
                
                if not league:
                    print(f"❌ {league_name}: No encontrada en temporada 2025\n")
                    continue
                
                # Contar partidos por status
                total_stmt = select(func.count(MatchORM.id)).where(
                    MatchORM.league_id == league.id
                )
                total_result = await session.execute(total_stmt)
                total_matches = total_result.scalar()
                
                finished_stmt = select(func.count(MatchORM.id)).where(
                    and_(
                        MatchORM.league_id == league.id,
                        MatchORM.status == 'FT'
                    )
                )
                finished_result = await session.execute(finished_stmt)
                finished_matches = finished_result.scalar()
                
                pending_stmt = select(func.count(MatchORM.id)).where(
                    and_(
                        MatchORM.league_id == league.id,
                        MatchORM.status == 'NS'
                    )
                )
                pending_result = await session.execute(pending_stmt)
                pending_matches = pending_result.scalar()
                
                # Obtener partidos finalizados para calcular promedio
                matches_stmt = select(MatchORM).where(
                    and_(
                        MatchORM.league_id == league.id,
                        MatchORM.status == 'FT'
                    )
                )
                matches_result = await session.execute(matches_stmt)
                matches = matches_result.scalars().all()
                
                if matches:
                    home_goals = [m.home_goals for m in matches if m.home_goals is not None]
                    away_goals = [m.away_goals for m in matches if m.away_goals is not None]
                    
                    avg_home = sum(home_goals) / len(home_goals) if home_goals else 0
                    avg_away = sum(away_goals) / len(away_goals) if away_goals else 0
                    avg_total = avg_home + avg_away
                    
                    print(f"📊 {league_name}")
                    print(f"   Total partidos en BD: {total_matches}")
                    print(f"   Finalizados (FT): {finished_matches}")
                    print(f"   Pendientes (NS): {pending_matches}")
                    print(f"   ─────────────────────────────────")
                    print(f"   Promedio goles local: {avg_home:.2f}")
                    print(f"   Promedio goles visitante: {avg_away:.2f}")
                    print(f"   TOTAL: {avg_total:.2f} goles/partido")
                    print(f"   ─────────────────────────────────")
                    print(f"   Calculado desde {finished_matches} partidos finalizados")
                    print()
                else:
                    print(f"❌ {league_name}: Sin partidos finalizados\n")
        
        print("="*80)
        print("EXPLICACIÓN")
        print("="*80 + "\n")
        print("Los promedios se calculan SOLO con partidos finalizados (status='FT')")
        print("porque son los únicos que tienen resultados reales (home_goals, away_goals).")
        print("\nPartidos pendientes (status='NS') NO se usan para calcular promedios")
        print("porque aún no tienen resultado.\n")
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
