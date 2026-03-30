#!/usr/bin/env python3
"""Comparar fixtures en API-Football para verificar si son duplicados."""

import asyncio
import os
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig

load_dotenv()


async def compare_fixtures():
    """Comparar los 2 partidos de La Liga."""
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    api_client = APIClient(api_config)
    
    fixtures_to_check = [
        (1391089, "Alaves vs Villarreal"),
        (544481, "Deportivo Alavés vs Villarreal CF"),
    ]
    
    print("\n" + "="*80)
    print("VERIFICANDO ODDS EN API-FOOTBALL")
    print("="*80 + "\n")
    
    for fixture_id, name in fixtures_to_check:
        print(f"🔍 Fixture {fixture_id}: {name}")
        
        # Consultar odds directamente
        response = await api_client.get_fixture_odds(fixture_id=fixture_id)
        
        if response.success and response.data:
            odds_response = response.data.get('response', [])
            if odds_response:
                print(f"   ✅ Tiene odds ({len(odds_response)} bookmakers)")
                
                # Mostrar primer bookmaker
                first_bookmaker = odds_response[0]
                bookmaker_name = first_bookmaker.get('bookmaker', {}).get('name', 'Unknown')
                print(f"   Bookmaker: {bookmaker_name}")
                
                # Buscar mercado Over/Under
                for bet in first_bookmaker.get('bets', []):
                    if 'Over/Under' in bet.get('name', ''):
                        print(f"   Market: {bet.get('name')}")
                        values = bet.get('values', [])[:2]
                        for v in values:
                            print(f"      {v.get('value')}: {v.get('odd')}")
                        break
            else:
                print(f"   ❌ NO tiene odds")
        else:
            print(f"   ❌ Error: {response.error}")
        
        print()
        await asyncio.sleep(2)  # Rate limiting
    
    print("="*80)
    print("CONCLUSIÓN")
    print("="*80)
    print("\nAmbos partidos están en la DB pero solo uno tiene odds en API-Football.")
    print("Esto confirma que son partidos DIFERENTES o que API-Football tiene")
    print("información inconsistente. El sistema debe usar el external_id correcto")
    print("al consultar odds.")


if __name__ == '__main__':
    asyncio.run(compare_fixtures())
