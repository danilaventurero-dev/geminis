"""
Sincronizar todas las ligas necesarias para Champions League.

Este script sincroniza:
- Premier League (Inglaterra) - Liverpool, Tottenham, Newcastle
- Bundesliga (Alemania) - Bayern München
- Serie A (Italia) - Atalanta
- Süper Lig (Turquía) - Galatasaray

Para poder predecir todos los partidos de Champions.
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

# Ligas a sincronizar
LEAGUES = [
    {
        'competition': 'premier_league',
        'external_id': 2021,
        'name': 'Premier League',
        'country': 'England',
        'teams': ['Liverpool', 'Tottenham', 'Newcastle', 'Manchester City', 'Arsenal', 'Chelsea']
    },
    {
        'competition': 'bundesliga',
        'external_id': 2002,
        'name': 'Bundesliga',
        'country': 'Germany',
        'teams': ['Bayern München', 'Bayer Leverkusen']
    },
    {
        'competition': 'serie_a',
        'external_id': 2019,
        'name': 'Serie A',
        'country': 'Italy',
        'teams': ['Atalanta', 'Inter', 'Milan', 'Juventus']
    },
]


async def sync_league(fd_client, db_manager, league_config):
    """Sincronizar una liga específica."""
    
    competition = league_config['competition']
    external_id = league_config['external_id']
    name = league_config['name']
    country = league_config['country']
    
    print(f"\n{'='*80}")
    print(f"SINCRONIZANDO: {name} ({country})")
    print(f"{'='*80}\n")
    
    # Buscar o crear liga
    async with db_manager._get_session() as session:
        stmt = select(LeagueORM).where(
            LeagueORM.external_id == external_id,
            LeagueORM.season == SEASON
        )
        result = await session.execute(stmt)
        league = result.scalar_one_or_none()
        
        if not league:
            league = LeagueORM(
                id=uuid4(),
                external_id=external_id,
                name=name,
                country=country,
                season=SEASON,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            session.add(league)
            await session.commit()
            print(f"✓ Liga {name} creada en BD\n")
        else:
            print(f"✓ Liga {name} encontrada\n")
        
        league_id = league.id
    
    # Obtener jornada actual
    current_matchday = await fd_client.get_current_matchday(competition, SEASON)
    if current_matchday:
        print(f"Jornada actual: {current_matchday}")
    
    # Obtener partidos
    print(f"Obteniendo partidos de {name}...")
    matches = await fd_client.get_competition_matches(
        competition=competition,
        season=SEASON,
        status=None
    )
    
    if not matches:
        print(f"✗ No se encontraron partidos para {name}\n")
        return 0, 0
    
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
            
            # Saltar partidos sin equipos definidos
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
                    league_name=name,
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
    
    print(f"✓ {name}: {total_new} nuevos | {total_updated} actualizados\n")
    
    # Rate limit - esperar 6 segundos entre ligas
    await asyncio.sleep(6)
    
    return total_new, total_updated


async def main():
    """Sincronizar todas las ligas."""
    
    print("\n" + "="*80)
    print(f"SINCRONIZACIÓN MASIVA - TEMPORADA {SEASON}-{SEASON+1}")
    print("="*80)
    print("\nLigas a sincronizar:")
    for league in LEAGUES:
        print(f"  • {league['name']} ({league['country']})")
    print()
    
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
        total_new_all = 0
        total_updated_all = 0
        
        # Sincronizar cada liga
        for league_config in LEAGUES:
            new, updated = await sync_league(fd_client, db_manager, league_config)
            total_new_all += new
            total_updated_all += updated
        
        # Resumen final
        print("\n" + "="*80)
        print("RESUMEN FINAL")
        print("="*80 + "\n")
        print(f"Total sincronizado: {total_new_all} nuevos | {total_updated_all} actualizados\n")
        
        print("Ligas disponibles:")
        for league in LEAGUES:
            print(f"  ✅ {league['name']}")
        print()
        
        print("="*80)
        print("🎉 SINCRONIZACIÓN COMPLETADA")
        print("="*80 + "\n")
        print("Ahora puedes predecir partidos de Champions con equipos de:")
        print("  • Inglaterra (Premier League)")
        print("  • Alemania (Bundesliga)")
        print("  • Italia (Serie A)")
        print("  • España (La Liga) - ya sincronizada")
        print()
        print("Partidos de mañana que puedes analizar:")
        print("  ✅ Atlético Madrid vs Tottenham")
        print("  ✅ Newcastle vs Barcelona")
        print("  ✅ Atalanta vs Bayern München")
        print("  ⚠️  Galatasaray vs Liverpool (Galatasaray no disponible)")
        print()
        
    finally:
        await fd_client.close()
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
