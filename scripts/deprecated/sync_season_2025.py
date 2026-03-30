"""
Script para sincronizar TODA la temporada 2025-2026 de La Liga.

Sincroniza jornadas 1-27 (todas las jugadas hasta ahora).
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.football_data_client import FootballDataClient
from src.logging_config import setup_logging, get_logger
from src.db_models import LeagueORM, MatchORM


async def main():
    """Sincronizar temporada completa 2025-2026."""
    
    FOOTBALL_DATA_API_KEY = "def2cb66b5c74dc5be24e85dcf4d0fe4"
    SEASON = 2025
    
    print("\n" + "="*80)
    print(f"SINCRONIZACIÓN COMPLETA - LA LIGA {SEASON}-{SEASON+1}")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    logger = get_logger(__name__)
    
    fd_client = FootballDataClient(FOOTBALL_DATA_API_KEY)
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        print(f"1. Consultando jornada actual de La Liga {SEASON}-{SEASON+1}...")
        current_matchday = await fd_client.get_current_matchday("la_liga", SEASON)
        print(f"   ✓ Jornada actual: {current_matchday}\n")
        
        if not current_matchday:
            print("   ✗ No se pudo obtener la jornada actual")
            return
        
        # Sincronizar TODAS las jornadas hasta la actual
        jornadas_to_sync = list(range(1, current_matchday + 1))
        
        print(f"2. Sincronizando jornadas 1 a {current_matchday}")
        print(f"   Total: {len(jornadas_to_sync)} jornadas\n")
        
        # Buscar o crear liga
        async with db_manager._get_session() as session:
            from sqlalchemy import select
            
            stmt = select(LeagueORM).where(
                LeagueORM.external_id == 2014,
                LeagueORM.season == SEASON
            )
            result = await session.execute(stmt)
            league = result.scalar_one_or_none()
            
            if not league:
                from uuid import uuid4
                league = LeagueORM(
                    id=uuid4(),
                    external_id=2014,
                    name="La Liga",
                    country="Spain",
                    season=SEASON,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                session.add(league)
                await session.commit()
                print(f"   ✓ Liga creada: {league.name} (Season {league.season})")
            else:
                print(f"   ✓ Liga encontrada: {league.name} (Season {league.season})")
            
            league_id = league.id
            print(f"   ID: {league_id}\n")
        
        # Sincronizar cada jornada
        total_new = 0
        total_updated = 0
        
        for idx, matchday in enumerate(jornadas_to_sync, 1):
            print(f"3. Jornada {matchday} ({idx}/{len(jornadas_to_sync)})...", end=" ")
            
            # Obtener partidos (todos los estados)
            fd_matches = await fd_client.get_competition_matches(
                competition="la_liga",
                season=SEASON,
                matchday=matchday,
                status=None
            )
            
            # Guardar en BD
            new = 0
            updated = 0
            async with db_manager._get_session() as session:
                for fd_match in fd_matches:
                    try:
                        match_id = fd_match.get('id')
                        utc_date = fd_match.get('utcDate')
                        
                        status_map = {
                            'FINISHED': 'FT',
                            'SCHEDULED': 'NS',
                            'TIMED': 'NS',
                            'LIVE': 'LIVE',
                            'IN_PLAY': 'LIVE',
                            'PAUSED': 'HT',
                            'POSTPONED': 'POSTP',
                            'CANCELLED': 'CANC',
                            'SUSPENDED': 'SUSP'
                        }
                        status = status_map.get(fd_match.get('status'), 'NS')
                        
                        home_team = fd_match.get('homeTeam', {}).get('name', 'Unknown')
                        away_team = fd_match.get('awayTeam', {}).get('name', 'Unknown')
                        
                        score = fd_match.get('score', {})
                        full_time = score.get('fullTime', {})
                        home_goals = full_time.get('home')
                        away_goals = full_time.get('away')
                        
                        fecha = datetime.fromisoformat(utc_date.replace('Z', '+00:00'))
                        
                        from sqlalchemy import select
                        stmt = select(MatchORM).where(MatchORM.external_id == match_id)
                        result = await session.execute(stmt)
                        existing = result.scalar_one_or_none()
                        
                        if existing:
                            existing.home_goals = home_goals
                            existing.away_goals = away_goals
                            existing.status = status
                            existing.fecha = fecha
                            existing.updated_at = datetime.utcnow()
                            updated += 1
                        else:
                            from uuid import uuid4
                            match_orm = MatchORM(
                                id=uuid4(),
                                external_id=match_id,
                                league_id=league_id,
                                league_name="La Liga",
                                fecha=fecha,
                                home_team=home_team,
                                away_team=away_team,
                                status=status,
                                round=matchday,
                                home_goals=home_goals,
                                away_goals=away_goals,
                                home_xg=None,
                                away_xg=None,
                                odds_over_25=None,
                                odds_under_25=None,
                                odds_timestamp=None,
                                created_at=datetime.utcnow(),
                                updated_at=datetime.utcnow()
                            )
                            session.add(match_orm)
                            new += 1
                        
                    except Exception as e:
                        logger.error(f"Error guardando partido: {e}")
                        continue
                
                await session.commit()
            
            print(f"✓ Nuevos: {new} | Actualizados: {updated}")
            total_new += new
            total_updated += updated
            
            # Rate limit: 10 llamadas/minuto
            if idx < len(jornadas_to_sync):
                await asyncio.sleep(6)
        
        print("\n" + "="*80)
        print("SINCRONIZACIÓN COMPLETADA")
        print("="*80)
        print(f"Nuevos partidos: {total_new}")
        print(f"Actualizados: {total_updated}")
        print(f"Total: {total_new + total_updated}")
        print("="*80 + "\n")
        
        # Mostrar resumen
        print("Resumen por estado:\n")
        async with db_manager._get_session() as session:
            from sqlalchemy import select, func
            
            stmt = select(
                MatchORM.status,
                func.count(MatchORM.id)
            ).where(
                MatchORM.league_id == league_id
            ).group_by(MatchORM.status)
            
            result = await session.execute(stmt)
            rows = result.all()
            
            for status, count in rows:
                status_names = {
                    'FT': 'Finalizados',
                    'NS': 'Programados',
                    'LIVE': 'En vivo',
                    'HT': 'Medio tiempo',
                    'POSTP': 'Pospuestos',
                    'CANC': 'Cancelados'
                }
                print(f"  {status_names.get(status, status)}: {count}")
        
        print()
        
    finally:
        await fd_client.close()
        await db_manager.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nSincronización interrumpida por el usuario")
    except Exception as e:
        print(f"\n\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
