#!/usr/bin/env python3
"""Script para probar consulta de odds en API-Football."""

import asyncio
import os
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig

load_dotenv()


async def test_odds_for_fixture(api_client: APIClient, fixture_id: int, home_team: str, away_team: str):
    """Probar obtener odds para un fixture específico."""
    print(f"\n{'='*80}")
    print(f"🔍 Consultando odds para: {home_team} vs {away_team}")
    print(f"   Fixture ID: {fixture_id}")
    print(f"{'='*80}")
    
    try:
        # Consultar odds
        odds_data = await api_client.get_fixture_odds(fixture_id=fixture_id)
        
        if not odds_data.success or not odds_data.data:
            print("❌ No se encontraron odds")
            print(f"   Error: {odds_data.error}")
            return False
        
        response_data = odds_data.data.get('response', [])
        
        if not response_data:
            print("❌ No hay datos de odds en la respuesta")
            return False
        
        print(f"✅ Odds encontradas!")
        print(f"   Bookmakers disponibles: {len(response_data)}")
        
        # Mostrar primeros bookmakers
        for bookmaker_data in response_data[:3]:
            bookmaker_name = bookmaker_data.get('bookmaker', {}).get('name', 'Unknown')
            print(f"\n   📊 {bookmaker_name}")
            
            for bet in bookmaker_data.get('bets', []):
                bet_name = bet.get('name', '')
                if 'Goals Over/Under' in bet_name or 'Over/Under' in bet_name:
                    print(f"      Market: {bet_name}")
                    for value in bet.get('values', [])[:4]:
                        print(f"         {value.get('value')}: {value.get('odd')}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


async def main():
    """Probar odds para los partidos de hoy."""
    # Configuración de API
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    api_client = APIClient(api_config)
    
    # Partidos de La Liga para probar
    test_fixtures = [
        (1391089, "Alaves", "Villarreal"),
        (544481, "Deportivo Alavés", "Villarreal CF"),
    ]
    
    print("\n" + "="*80)
    print("PRUEBA DE CONSULTA DE ODDS EN API-FOOTBALL")
    print("="*80)
    
    results = []
    for fixture_id, home, away in test_fixtures:
        success = await test_odds_for_fixture(api_client, fixture_id, home, away)
        results.append((fixture_id, home, away, success))
        await asyncio.sleep(2)  # Rate limiting
    
    # Resumen
    print("\n" + "="*80)
    print("RESUMEN")
    print("="*80)
    for fixture_id, home, away, success in results:
        status = "✅" if success else "❌"
        print(f"{status} {fixture_id}: {home} vs {away}")


if __name__ == '__main__':
    asyncio.run(main())
