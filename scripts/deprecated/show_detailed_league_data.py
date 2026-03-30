"""
Mostrar detalle completo de partidos en BD: liga, temporada, jornadas.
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
    """Mostrar detalle de partidos por liga."""
    
    print("\n" + "="*80)
    print("DETALLE DE PARTIDOS EN BASE DE DATOS")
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
                # Buscar TODAS las instancias de esta liga
                league_stmt = select(LeagueORM).where(
                    LeagueORM.name == league_name
                ).order_by(LeagueORM.season.desc())
                league_result = await session.execute(league_stmt)
                leagues = league_result.scalars().all()
                
                if not leagues:
                    print(f"❌ {league_name}: No encontrada\n")
                    continue
                
                print(f"{'='*80}")
                print(f"📊 {league_name}")
                print(f"{'='*80}\n")
                
                for league in leagues:
                    # Estadísticas por status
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
                    
                    # Rango de jornadas
                    rounds_stmt = select(
                        func.min(MatchORM.round),
                        func.max(MatchORM.round)
                    ).where(
                        MatchORM.league_id == league.id
                    )
                    rounds_result = await session.execute(rounds_stmt)
                    min_round, max_round = rounds_result.one()
                    
                    # Jornadas finalizadas vs pendientes
                    finished_rounds_stmt = select(
                        func.count(func.distinct(MatchORM.round))
                    ).where(
                        and_(
                            MatchORM.league_id == league.id,
                            MatchORM.status == 'FT'
                        )
                    )
                    finished_rounds_result = await session.execute(finished_rounds_stmt)
                    finished_rounds = finished_rounds_result.scalar()
                    
                    pending_rounds_stmt = select(
                        func.count(func.distinct(MatchORM.round))
                    ).where(
                        and_(
                            MatchORM.league_id == league.id,
                            MatchORM.status == 'NS'
                        )
                    )
                    pending_rounds_result = await session.execute(pending_rounds_stmt)
                    pending_rounds = pending_rounds_result.scalar()
                    
                    # Calcular promedio si hay partidos finalizados
                    avg_text = ""
                    if finished_matches > 0:
                        matches_stmt = select(MatchORM).where(
                            and_(
                                MatchORM.league_id == league.id,
                                MatchORM.status == 'FT'
                            )
                        )
                        matches_result = await session.execute(matches_stmt)
                        matches = matches_result.scalars().all()
                        
                        home_goals = [m.home_goals for m in matches if m.home_goals is not None]
                        away_goals = [m.away_goals for m in matches if m.away_goals is not None]
                        
                        if home_goals and away_goals:
                            avg_home = sum(home_goals) / len(home_goals)
                            avg_away = sum(away_goals) / len(away_goals)
                            avg_total = avg_home + avg_away
                            avg_text = f" → Promedio: {avg_total:.2f} goles/partido"
                    
                    print(f"  Temporada: {league.season}")
                    print(f"  País: {league.country}")
                    print(f"  External ID: {league.external_id}")
                    print(f"  ─────────────────────────────────────────")
                    print(f"  Total partidos: {total_matches}")
                    print(f"  Finalizados (FT): {finished_matches}{avg_text}")
                    print(f"  Pendientes (NS): {pending_matches}")
                    print(f"  ─────────────────────────────────────────")
                    if min_round and max_round:
                        print(f"  Jornadas: {min_round} a {max_round}")
                        print(f"  Jornadas con partidos finalizados: {finished_rounds}")
                        print(f"  Jornadas con partidos pendientes: {pending_rounds}")
                    else:
                        print(f"  Jornadas: Sin información")
                    print()
        
        print("="*80)
        print("RESUMEN")
        print("="*80 + "\n")
        print("Cada liga puede tener múltiples temporadas en la BD.")
        print("Los promedios se calculan SOLO con partidos finalizados (FT).")
        print("Las jornadas indican qué parte de la temporada está sincronizada.\n")
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
