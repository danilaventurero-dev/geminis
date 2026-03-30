"""
Sincronizar UEFA Champions League 2025-2026.

Este script sincroniza partidos de Champions League. Para las predicciones,
el sistema usará automáticamente estadísticas de las ligas domésticas de cada equipo.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.football_data_client import FootballDataClient
from src.database_manager import DatabaseManager
from src.configuration_manager import ConfigurationManager
from src.db_models import LeagueORM, MatchORM
from src.logging_config import setup_logging, get_logger
from sqlalchemy import select
from uuid import uuid4
from datetime import datetime


FOOTBALL_DATA_API_KEY = "def2cb66b5c74dc5be24e85dcf4d0fe4"
SEASON = 2025


async def main():
    """Sincronizar Champions League."""
    
    print("\n" + "="*80)
    print(f"SINCRONIZACIÓN - UEFA CHAMPIONS LEAGUE {SEASON}-{SEASON+1}")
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
    
    # Clientes
    fd_client = FootballDataClient(FOOTBALL_DATA_API_KEY)
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        # Buscar o crear liga Champions
        async with db_manager._get_session() as session:
            stmt = select(LeagueORM).where(
                LeagueORM.external_id == 2001,
                LeagueORM.season == SEASON
            )
            result = await session.execute(stmt)
            league = result.scalar_one_or_none()
            
            if not league:
                league = LeagueORM(
                    id=uuid4(),
                    external_id=2001,
                    name="UEFA Champions League",
                    country="Europe",
                    season=SEASON,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                session.add(league)
                await session.commit()
                print("✓ Liga Champions creada en BD\n")
            else:
                print(f"✓ Liga Champions encontrada: {league.name}\n")
            
            league_id = league.id
        
        # Obtener jornada actual
        current_matchday = await fd_client.get_current_matchday("champions_league", SEASON)
        if current_matchday:
            print(f"Jornada actual: {current_matchday}")
            print(f"Sincronizando jornadas 1-{current_matchday}...\n")
        else:
            print("Obteniendo todos los partidos disponibles...\n")
        
        # Obtener partidos
        matches = await fd_client.get_competition_matches(
            competition="champions_league",
            season=SEASON,
            status=None  # Todos los estados
        )
        
        if not matches:
            print("✗ No se encontraron partidos\n")
            return
        
        print(f"✓ {len(matches)} partidos encontrados\n")
        
        # Guardar en BD
        total_new = 0
        total_updated = 0
        
        async with db_manager._get_session() as session:
            for fd_match in matches:
                match_id = fd_match.get('id')
                
                # Buscar si ya existe
                stmt = select(MatchORM).where(MatchORM.external_id == match_id)
                result = await session.execute(stmt)
                existing = result.scalar_one_or_none()
                
                # Mapear estado
                status_map = {
                    'FINISHED': 'FT',
                    'SCHEDULED': 'NS',
                    'TIMED': 'NS',
                    'IN_PLAY': 'LIVE',
                    'PAUSED': 'HT',
                    'POSTPONED': 'POSTP',
                    'CANCELLED': 'CANC',
                    'SUSPENDED': 'SUSP'
                }
                status = status_map.get(fd_match.get('status'), 'NS')
                
                # Extraer datos
                home_team = fd_match.get('homeTeam', {}).get('name')
                away_team = fd_match.get('awayTeam', {}).get('name')
                
                # Saltar partidos sin equipos definidos (eliminatorias futuras)
                if not home_team or not away_team:
                    continue
                
                score = fd_match.get('score', {})
                full_time = score.get('fullTime', {})
                home_goals = full_time.get('home')
                away_goals = full_time.get('away')
                
                fecha = datetime.fromisoformat(fd_match.get('utcDate').replace('Z', '+00:00'))
                matchday = fd_match.get('matchday')
                
                if existing:
                    # Actualizar
                    existing.home_goals = home_goals
                    existing.away_goals = away_goals
                    existing.status = status
                    existing.fecha = fecha
                    existing.round = matchday
                    existing.updated_at = datetime.utcnow()
                    total_updated += 1
                else:
                    # Crear nuevo
                    match_orm = MatchORM(
                        id=uuid4(),
                        external_id=match_id,
                        league_id=league_id,
                        league_name="UEFA Champions League",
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
                    total_new += 1
            
            await session.commit()
        
        print("="*80)
        print(f"✓ Completado: {total_new} nuevos | {total_updated} actualizados")
        print("="*80 + "\n")
        
        # Mostrar algunos partidos próximos
        async with db_manager._get_session() as session:
            stmt = select(MatchORM).where(
                MatchORM.league_id == league_id,
                MatchORM.status == 'NS'
            ).order_by(MatchORM.fecha).limit(5)
            
            result = await session.execute(stmt)
            upcoming = result.scalars().all()
            
            if upcoming:
                print("PRÓXIMOS PARTIDOS:\n")
                for match in upcoming:
                    print(f"  {match.fecha.strftime('%Y-%m-%d %H:%M')} | {match.home_team} vs {match.away_team}")
                print()
        
        print("="*80)
        print("⚠️  IMPORTANTE PARA PREDICCIONES")
        print("="*80 + "\n")
        print("El sistema usará estadísticas de ligas domésticas para predecir Champions.")
        print("Asegúrate de tener sincronizadas las siguientes ligas:\n")
        print("  • La Liga (España) - py main.py sync-season")
        print("  • Premier League (Inglaterra)")
        print("  • Bundesliga (Alemania)")
        print("  • Serie A (Italia)")
        print("  • Ligue 1 (Francia)\n")
        print("Para sincronizar otras ligas, necesitarás crear scripts similares")
        print("o agregar comandos al CLI principal.\n")
        
    finally:
        await fd_client.close()
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
