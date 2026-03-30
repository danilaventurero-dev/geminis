"""
Test detallado de API-Football odds con diferentes parámetros.

Según la documentación:
- Bookmaker IDs: Bet365=8, Betfair=11, etc.
- Bet IDs: Goals Over/Under=5
- Proporciona cuotas 1-14 días antes del partido
"""

import asyncio
import sys
import json
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.api_client import APIClient
from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import LeagueORM, MatchORM
from src.logging_config import setup_logging
from sqlalchemy import select, and_


async def get_today_champions_matches(db_manager: DatabaseManager):
    """Obtener partidos de Champions League de hoy."""
    
    today = datetime.now().date()
    today_start = datetime.combine(today, datetime.min.time())
    today_end = datetime.combine(today, datetime.max.time())
    
    async with db_manager._get_session() as session:
        stmt = select(MatchORM, LeagueORM).join(
            LeagueORM, MatchORM.league_id == LeagueORM.id
        ).where(
            and_(
                MatchORM.status == 'NS',
                MatchORM.fecha >= today_start,
                MatchORM.fecha <= today_end,
                LeagueORM.external_id == 2001  # Champions League
            )
        ).order_by(MatchORM.fecha)
        
        result = await session.execute(stmt)
        matches_with_leagues = result.all()
    
    return matches_with_leagues


async def test_odds_with_params(api_client: APIClient, fixture_id: int, match_name: str):
    """
    Probar diferentes combinaciones de parámetros para obtener cuotas.
    """
    
    print(f"\n{'='*80}")
    print(f"FIXTURE: {match_name} (ID: {fixture_id})")
    print(f"{'='*80}\n")
    
    # Test 1: Sin parámetros adicionales (como antes)
    print("Test 1: Sin parámetros adicionales")
    print("-" * 40)
    response = await api_client._make_request("GET", "/odds", params={'fixture': fixture_id})
    
    if response.success and response.data:
        results = len(response.data.get('response', []))
        print(f"✓ Respuesta exitosa: {results} bookmakers")
        if results > 0:
            print(json.dumps(response.data, indent=2)[:500] + "...")
    else:
        print(f"✗ Sin resultados")
    
    await asyncio.sleep(1)
    
    # Test 2: Con bookmaker específico (Bet365 = 8)
    print("\nTest 2: Con Bet365 (bookmaker=8)")
    print("-" * 40)
    response = await api_client._make_request("GET", "/odds", params={
        'fixture': fixture_id,
        'bookmaker': 8
    })
    
    if response.success and response.data:
        results = len(response.data.get('response', []))
        print(f"✓ Respuesta exitosa: {results} bookmakers")
        if results > 0:
            print(json.dumps(response.data, indent=2)[:500] + "...")
    else:
        print(f"✗ Sin resultados")
    
    await asyncio.sleep(1)
    
    # Test 3: Con bet type específico (Goals Over/Under = 5)
    print("\nTest 3: Con Goals Over/Under (bet=5)")
    print("-" * 40)
    response = await api_client._make_request("GET", "/odds", params={
        'fixture': fixture_id,
        'bet': 5
    })
    
    if response.success and response.data:
        results = len(response.data.get('response', []))
        print(f"✓ Respuesta exitosa: {results} bookmakers")
        if results > 0:
            print(json.dumps(response.data, indent=2)[:500] + "...")
    else:
        print(f"✗ Sin resultados")
    
    await asyncio.sleep(1)
    
    # Test 4: Con ambos parámetros
    print("\nTest 4: Con Bet365 + Goals Over/Under (bookmaker=8, bet=5)")
    print("-" * 40)
    response = await api_client._make_request("GET", "/odds", params={
        'fixture': fixture_id,
        'bookmaker': 8,
        'bet': 5
    })
    
    if response.success and response.data:
        results = len(response.data.get('response', []))
        print(f"✓ Respuesta exitosa: {results} bookmakers")
        if results > 0:
            data = response.data
            print("\nEstructura completa:")
            print(json.dumps(data, indent=2, ensure_ascii=False))
            
            # Extraer cuotas O/U 2.5
            if data.get('response'):
                for bookmaker_data in data['response']:
                    for bet in bookmaker_data.get('bets', []):
                        if bet.get('id') == 5:  # Goals Over/Under
                            print("\n✅ CUOTAS ENCONTRADAS:")
                            for value in bet.get('values', []):
                                print(f"  • {value.get('value')}: {value.get('odd')}")
    else:
        print(f"✗ Sin resultados")


async def main():
    """Test detallado de API-Football odds."""
    
    print("\n" + "="*80)
    print("TEST DETALLADO - API-FOOTBALL ODDS")
    print("="*80 + "\n")
    
    # Cargar configuración
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    api_client = APIClient(config.api)
    
    try:
        # Obtener partidos de hoy
        matches_with_leagues = await get_today_champions_matches(db_manager)
        
        if not matches_with_leagues:
            print("❌ No hay partidos de Champions League hoy")
            return
        
        print(f"Partidos de hoy: {len(matches_with_leagues)}\n")
        
        # Probar con el primer partido
        match, league = matches_with_leagues[0]
        fixture_id = match.external_id
        match_name = f"{match.home_team} vs {match.away_team}"
        
        if not fixture_id:
            print("❌ El partido no tiene fixture_id")
            return
        
        await test_odds_with_params(api_client, fixture_id, match_name)
        
        # Resumen
        print("\n" + "="*80)
        print("CONCLUSIÓN")
        print("="*80 + "\n")
        
        rate_status = api_client.get_rate_limit_status()
        requests_made = rate_status.get('current_count', 0)
        print(f"Requests realizados: {requests_made}")
        print("\nSi algún test devolvió cuotas, API-Football es viable.")
        print("Si todos devolvieron vacío, el tier gratuito puede no incluir cuotas.")
        print()
        
    finally:
        await api_client.close()
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
