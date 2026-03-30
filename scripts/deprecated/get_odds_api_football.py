"""
Obtener cuotas Over/Under 2.5 usando API-Football.

Este script usa API-Football (que ya tenemos configurado) para obtener
las cuotas de los partidos de Champions League de mañana.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.api_client import APIClient
from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import LeagueORM, MatchORM
from src.logging_config import setup_logging, get_logger
from sqlalchemy import select, and_


logger = get_logger(__name__)


async def get_tomorrow_matches(db_manager: DatabaseManager):
    """Obtener partidos de mañana de la base de datos."""
    
    tomorrow = datetime.now().date() + timedelta(days=1)
    tomorrow_start = datetime.combine(tomorrow, datetime.min.time())
    tomorrow_end = datetime.combine(tomorrow, datetime.max.time())
    
    async with db_manager._get_session() as session:
        stmt = select(MatchORM, LeagueORM).join(
            LeagueORM, MatchORM.league_id == LeagueORM.id
        ).where(
            and_(
                MatchORM.status == 'NS',
                MatchORM.fecha >= tomorrow_start,
                MatchORM.fecha <= tomorrow_end,
                LeagueORM.external_id == 2001  # Champions League
            )
        ).order_by(MatchORM.fecha)
        
        result = await session.execute(stmt)
        matches_with_leagues = result.all()
    
    return matches_with_leagues


async def get_odds_from_api_football(api_client: APIClient, fixture_id: int):
    """
    Obtener cuotas Over/Under 2.5 de API-Football.
    
    Args:
        api_client: Cliente de API-Football
        fixture_id: ID del fixture en API-Football
    
    Returns:
        Dict con cuotas o None
    """
    try:
        response = await api_client.get_fixture_odds(fixture_id)
        
        if not response.success:
            logger.warning(f"Error obteniendo cuotas para fixture {fixture_id}: {response.error}")
            return None
        
        data = response.data
        
        if not data or 'response' not in data:
            logger.warning(f"No hay datos de cuotas para fixture {fixture_id}")
            return None
        
        # API-Football devuelve múltiples bookmakers
        # Buscamos Over/Under 2.5 en cualquier bookmaker
        for bookmaker_data in data['response']:
            bookmaker_name = bookmaker_data.get('bookmaker', {}).get('name', 'Unknown')
            
            for bet in bookmaker_data.get('bets', []):
                bet_name = bet.get('name', '')
                
                # Buscar "Goals Over/Under" o similar
                if 'over' in bet_name.lower() and 'under' in bet_name.lower():
                    
                    # Buscar el valor 2.5
                    for value in bet.get('values', []):
                        if value.get('value') == '2.5':
                            odds = value.get('odd')
                            
                            if odds:
                                # API-Football solo da una cuota (Over o Under)
                                # Necesitamos ambas, así que buscamos las dos
                                over_odd = None
                                under_odd = None
                                
                                for v in bet.get('values', []):
                                    if v.get('value') == 'Over 2.5':
                                        over_odd = float(v.get('odd'))
                                    elif v.get('value') == 'Under 2.5':
                                        under_odd = float(v.get('odd'))
                                
                                if over_odd and under_odd:
                                    return {
                                        'odds_over_25': over_odd,
                                        'odds_under_25': under_odd,
                                        'bookmaker': bookmaker_name
                                    }
        
        logger.warning(f"No se encontraron cuotas O/U 2.5 para fixture {fixture_id}")
        return None
        
    except Exception as e:
        logger.error(f"Error obteniendo cuotas: {e}")
        return None


async def main():
    """Obtener cuotas de API-Football para partidos de mañana."""
    
    print("\n" + "="*80)
    print("OBTENER CUOTAS - API-FOOTBALL")
    print("="*80 + "\n")
    
    # Cargar configuración
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    # Inicializar clientes
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    api_client = APIClient(config.api)
    
    try:
        # Obtener partidos de mañana
        print("Obteniendo partidos de mañana...\n")
        matches_with_leagues = await get_tomorrow_matches(db_manager)
        
        if not matches_with_leagues:
            print("❌ No hay partidos de Champions League mañana")
            return
        
        print(f"✓ {len(matches_with_leagues)} partidos encontrados:\n")
        
        # Para cada partido, obtener cuotas
        results = []
        
        for match, league in matches_with_leagues:
            fixture_id = match.external_id
            home = match.home_team
            away = match.away_team
            fecha = match.fecha.strftime('%H:%M UTC')
            
            print(f"• {home} vs {away} ({fecha})")
            print(f"  Fixture ID: {fixture_id}")
            
            if not fixture_id:
                print("  ❌ Sin fixture_id en la base de datos")
                print()
                continue
            
            # Obtener cuotas
            odds = await get_odds_from_api_football(api_client, fixture_id)
            
            if odds:
                print(f"  ✅ Over 2.5: {odds['odds_over_25']:.2f} | Under 2.5: {odds['odds_under_25']:.2f}")
                print(f"  📊 Bookmaker: {odds['bookmaker']}")
                
                results.append({
                    'match': f"{home} vs {away}",
                    'odds': odds
                })
            else:
                print("  ❌ No se encontraron cuotas O/U 2.5")
            
            print()
            await asyncio.sleep(1)  # Rate limiting
        
        # Resumen
        print("\n" + "="*80)
        print("RESUMEN")
        print("="*80 + "\n")
        
        if results:
            print(f"✅ {len(results)} partidos con cuotas disponibles:\n")
            for r in results:
                print(f"  • {r['match']}")
                print(f"    Over 2.5: {r['odds']['odds_over_25']:.2f} | Under 2.5: {r['odds']['odds_under_25']:.2f}")
                print()
        else:
            print("❌ No se encontraron cuotas para ningún partido")
            print("\nPosibles razones:")
            print("  1. API-Football aún no tiene las cuotas publicadas")
            print("  2. Los fixture_id en la base de datos no son correctos")
            print("  3. El tier gratuito no incluye cuotas (verificar plan)")
            print("\n💡 Alternativa: Esperar 12-24h para que The Odds API publique las cuotas")
        
        # Mostrar estado del rate limiter
        rate_status = api_client.get_rate_limit_status()
        requests_made = rate_status.get('requests_made', rate_status.get('current_count', 0))
        requests_limit = rate_status.get('requests_per_minute', rate_status.get('limit', 100))
        print(f"\n📊 Rate Limiter: {requests_made}/{requests_limit} requests")
        
    finally:
        await api_client.close()
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
