"""
Script para sincronizar partidos futuros de Football-Data.org.

Este script obtiene partidos programados (SCHEDULED) de las próximas jornadas.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime
from uuid import UUID

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.football_data_client import FootballDataClient
from src.logging_config import setup_logging, get_logger
from src.db_models import LeagueORM, MatchORM


async def main():
    """Sincronizar partidos futuros de Football-Data.org."""
    
    # API Key
    FOOTBALL_DATA_API_KEY = "def2cb66b5c74dc5be24e85dcf4d0fe4"
    
    print("\n" + "="*80)
    print("SINCRONIZACIÓN DE PARTIDOS FUTUROS - FOOTBALL-DATA.ORG")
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
    
    # Inicializar clientes
    fd_client = FootballDataClient(FOOTBALL_DATA_API_KEY)
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        # Determinar temporada actual (estamos en 2026, así que es 2025-2026)
        current_year = 2025  # Temporada 2025-2026
        
        # Obtener jornada actual
        print(f"1. Consultando jornada actual de La Liga {current_year}-{current_year+1}...")
        current_matchday = await fd_client.get_current_matchday("la_liga", current_year)
        print(f"   ✓ Jornada actual: {current_matchday}\n")
        
        if not current_matchday:
            print("   ✗ No se pudo obtener la jornada actual")
            return
        
        # Sincronizar jornadas futuras (actual + próximas 3)
        jornadas_to_sync = list(range(current_matchday, min(current_matchday + 4, 39)))
        
        print(f"2. Sincronizando jornadas futuras: {jornadas_to_sync[0]} a {jornadas_to_sync[-1]}\n")
        
        # Buscar o crear liga
        async with db_manager._get_session() as session:
            from sqlalchemy import select
            
            stmt = select(LeagueORM).where(
                LeagueORM.external_id == 2014,  # ID de Football-Data.org
                LeagueORM.season == current_year
            )
            result = await session.execute(stmt)
            league = result.scalar_one_or_none()
            
            if not league:
                # Crear liga
                from uuid import uuid4
                league = LeagueORM(
                    id=uuid4(),
                    external_id=2014,
                    name="La Liga",
                    country="Spain",
                    season=current_year,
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
        total_matches = 0
        for idx, matchday in enumerate(jornadas_to_sync, 1):
            print(f"3. Sincronizando Jornada {matchday} ({idx}/{len(jornadas_to_sync)})...")
            
            # Obtener TODOS los partidos (SCHEDULED + FINISHED)
            fd_matches = await fd_client.get_competition_matches(
                competition="la_liga",
                season=current_year,
                matchday=matchday,
                status=None  # Todos los estados
            )
            
            print(f"   ✓ Obtenidos {len(fd_matches)} partidos de Football-Data.org")
            
            # Guardar en BD
            saved = 0
            updated = 0
            async with db_manager._get_session() as session:
                for fd_match in fd_matches:
                    try:
                        # Extraer datos
                        match_id = fd_match.get('id')
                        utc_date = fd_match.get('utcDate')
                        
                        # Mapeo de estados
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
                        
                        # Equipos
                        home_team = fd_match.get('homeTeam', {}).get('name', 'Unknown')
                        away_team = fd_match.get('awayTeam', {}).get('name', 'Unknown')
                        
                        # Resultado (puede ser None si no ha empezado)
                        score = fd_match.get('score', {})
                        full_time = score.get('fullTime', {})
                        home_goals = full_time.get('home')
                        away_goals = full_time.get('away')
                        
                        # Fecha
                        fecha = datetime.fromisoformat(utc_date.replace('Z', '+00:00'))
                        
                        # Verificar si ya existe
                        from sqlalchemy import select
                        stmt = select(MatchORM).where(MatchORM.external_id == match_id)
                        result = await session.execute(stmt)
                        existing = result.scalar_one_or_none()
                        
                        if existing:
                            # Actualizar
                            existing.home_goals = home_goals
                            existing.away_goals = away_goals
                            existing.status = status
                            existing.fecha = fecha
                            existing.updated_at = datetime.utcnow()
                            updated += 1
                        else:
                            # Crear nuevo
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
                            saved += 1
                        
                    except Exception as e:
                        logger.error(f"Error guardando partido: {e}")
                        continue
                
                await session.commit()
            
            print(f"   ✓ Nuevos: {saved} | Actualizados: {updated}\n")
            total_matches += saved + updated
            
            # Esperar 6 segundos entre llamadas para respetar rate limit (10/min)
            if idx < len(jornadas_to_sync):
                await asyncio.sleep(6)
        
        print("="*80)
        print(f"SINCRONIZACIÓN COMPLETADA")
        print(f"Total de partidos procesados: {total_matches}")
        print("="*80 + "\n")
        
        # Mostrar partidos futuros
        print("Partidos próximos (status NS):\n")
        async with db_manager._get_session() as session:
            from sqlalchemy import select
            stmt = select(MatchORM).where(
                MatchORM.league_id == league_id,
                MatchORM.status == 'NS'
            ).order_by(MatchORM.fecha.asc()).limit(20)
            
            result = await session.execute(stmt)
            matches = result.scalars().all()
            
            if matches:
                for match in matches:
                    print(f"  Jornada {match.round}: {match.home_team} vs {match.away_team}")
                    print(f"    Fecha: {match.fecha.strftime('%Y-%m-%d %H:%M')} UTC")
                    print()
            else:
                print("  No hay partidos futuros programados\n")
        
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
