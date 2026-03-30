"""
Verificar qué partidos hay mañana y si tienen cuotas disponibles.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.the_odds_api_client import TheOddsAPIClient
from src.db_models import LeagueORM, MatchORM
from src.logging_config import setup_logging, get_logger
from sqlalchemy import select, and_


THE_ODDS_API_KEY = "2c4c3aa7d4c514d6d4c64b6ed1f9c83c"

# Mapeo de ligas
LEAGUE_MAPPING = {
    2014: 'soccer_spain_la_liga',
    2021: 'soccer_epl',
    2002: 'soccer_germany_bundesliga',
    2019: 'soccer_italy_serie_a',
    2015: 'soccer_france_ligue_one',
    2001: 'soccer_uefa_champs_league',
}


async def main():
    """Verificar partidos de mañana."""
    
    print("\n" + "="*80)
    print("PARTIDOS DE MAÑANA - MARTES 10 DE MARZO 2026")
    print("="*80 + "\n")
    
    # Configuración
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    odds_client = TheOddsAPIClient(THE_ODDS_API_KEY)
    
    try:
        # Fecha de mañana
        tomorrow = datetime.now().date() + timedelta(days=1)
        tomorrow_start = datetime.combine(tomorrow, datetime.min.time())
        tomorrow_end = datetime.combine(tomorrow, datetime.max.time())
        
        print(f"Buscando partidos para: {tomorrow.strftime('%d/%m/%Y')}\n")
        
        # Obtener partidos de mañana de todas las ligas
        async with db_manager._get_session() as session:
            stmt = select(MatchORM, LeagueORM).join(
                LeagueORM, MatchORM.league_id == LeagueORM.id
            ).where(
                and_(
                    MatchORM.status == 'NS',
                    MatchORM.fecha >= tomorrow_start,
                    MatchORM.fecha <= tomorrow_end,
                    LeagueORM.external_id.in_(list(LEAGUE_MAPPING.keys()))
                )
            ).order_by(MatchORM.fecha)
            
            result = await session.execute(stmt)
            matches_with_leagues = result.all()
        
        if not matches_with_leagues:
            print("✗ No hay partidos programados para mañana\n")
            return
        
        print(f"✓ {len(matches_with_leagues)} partidos encontrados en BD\n")
        
        # Agrupar por liga
        leagues_dict = {}
        for match, league in matches_with_leagues:
            if league.name not in leagues_dict:
                leagues_dict[league.name] = {
                    'league': league,
                    'matches': []
                }
            leagues_dict[league.name]['matches'].append(match)
        
        # Verificar cuotas para cada liga
        total_with_odds = 0
        total_with_ou25 = 0
        
        for league_name, data in leagues_dict.items():
            league = data['league']
            matches = data['matches']
            
            print(f"{'─'*80}")
            print(f"📊 {league_name} ({league.country})")
            print(f"{'─'*80}\n")
            
            sport_key = LEAGUE_MAPPING.get(league.external_id)
            if not sport_key:
                print(f"⚠️  Liga no soportada en The Odds API\n")
                continue
            
            # Obtener cuotas
            print(f"Verificando cuotas en The Odds API...")
            try:
                events = await odds_client.get_odds(sport=sport_key, markets="totals")
                print(f"✓ {len(events)} eventos con cuotas\n")
            except Exception as e:
                print(f"✗ Error: {e}\n")
                continue
            
            # Verificar cada partido
            print("Partidos de mañana:\n")
            for match in matches:
                hora = match.fecha.strftime('%H:%M')
                print(f"  {hora} | {match.home_team} vs {match.away_team}")
                
                # Buscar cuotas para este partido
                has_odds = False
                has_ou25 = False
                
                for event in events:
                    if odds_client.match_event_to_teams(event, match.home_team, match.away_team):
                        has_odds = True
                        odds_data = odds_client.extract_over_under_odds(event)
                        if odds_data:
                            has_ou25 = True
                            print(f"         ✅ Cuotas O/U 2.5: Over {odds_data['odds_over_25']:.2f} | Under {odds_data['odds_under_25']:.2f}")
                            total_with_ou25 += 1
                        else:
                            print(f"         ⚠️  Tiene cuotas pero no O/U 2.5")
                        total_with_odds += 1
                        break
                
                if not has_odds:
                    print(f"         ❌ Sin cuotas disponibles aún")
                
                print()
            
            print()
        
        # Resumen
        print("="*80)
        print("RESUMEN")
        print("="*80 + "\n")
        print(f"Total partidos mañana: {len(matches_with_leagues)}")
        print(f"Con cuotas disponibles: {total_with_odds}")
        print(f"Con cuotas Over/Under 2.5: {total_with_ou25}")
        print()
        
        if total_with_ou25 == 0:
            print("⏰ Las cuotas Over/Under 2.5 aún no están disponibles.")
            print("   Intenta de nuevo más tarde (típicamente 24h antes del partido).")
        elif total_with_ou25 < len(matches_with_leagues):
            print("⏰ Algunas cuotas aún no están disponibles.")
            print("   Intenta de nuevo más cerca de la hora del partido.")
        else:
            print("✅ Todas las cuotas están disponibles!")
            print("   Ejecuta: py scripts/detect_value_all_leagues.py")
        print()
        
        # Mostrar cuota API
        quota = odds_client.get_quota_info()
        print("="*80)
        print(f"API Requests: {quota['requests_used']} usados | {quota['requests_remaining']} restantes")
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()
        await odds_client.close()


if __name__ == '__main__':
    asyncio.run(main())
