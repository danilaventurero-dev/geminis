#!/usr/bin/env python3
"""Debug: Ver exactamente qué devuelve la API cuando consultamos por liga."""

import asyncio
import os
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig

load_dotenv()


async def debug_odds_query():
    """Comparar consulta por liga vs consulta por fixture."""
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    api_client = APIClient(api_config)
    
    # Datos del partido de La Liga
    league_id = 140
    season = 2025
    fixture_id = 1391089
    
    print("\n" + "="*80)
    print("DEBUG: COMPARACIÓN DE CONSULTAS DE ODDS")
    print("="*80 + "\n")
    
    # 1. Consultar por LIGA (como hace el workflow)
    print("1️⃣  CONSULTANDO POR LIGA (league=140, season=2025)")
    print("-"*80)
    
    response_league = await api_client._make_request(
        method="GET",
        endpoint='/odds',
        params={
            'league': league_id,
            'season': season
        }
    )
    
    if response_league.success and response_league.data:
        odds_list = response_league.data.get('response', [])
        print(f"✅ Respuesta exitosa")
        print(f"📊 Total de fixtures con odds: {len(odds_list)}")
        
        # Buscar nuestro fixture
        found = False
        for odds_item in odds_list:
            if odds_item['fixture']['id'] == fixture_id:
                found = True
                print(f"\n✅ ENCONTRADO fixture {fixture_id} en la respuesta")
                print(f"   Bookmakers: {len(odds_item.get('bookmakers', []))}")
                break
        
        if not found:
            print(f"\n❌ NO ENCONTRADO fixture {fixture_id} en la respuesta")
            print(f"\nFixtures en la respuesta:")
            for i, odds_item in enumerate(odds_list[:10], 1):
                fid = odds_item['fixture']['id']
                fixture_info = odds_item.get('fixture', {})
                league_info = odds_item.get('league', {})
                print(f"   {i}. Fixture {fid}")
                print(f"      League: {league_info.get('name', 'N/A')}")
                print(f"      Date: {fixture_info.get('date', 'N/A')}")
            if len(odds_list) > 10:
                print(f"   ... y {len(odds_list) - 10} más")
    else:
        print(f"❌ Error: {response_league.error}")
    
    print("\n" + "="*80)
    
    # 2. Consultar por FIXTURE (directo)
    print("\n2️⃣  CONSULTANDO POR FIXTURE (fixture=1391089)")
    print("-"*80)
    
    response_fixture = await api_client.get_fixture_odds(fixture_id=fixture_id)
    
    if response_fixture.success and response_fixture.data:
        odds_list_fixture = response_fixture.data.get('response', [])
        print(f"✅ Respuesta exitosa")
        print(f"📊 Fixtures con odds: {len(odds_list_fixture)}")
        
        if odds_list_fixture:
            odds_item = odds_list_fixture[0]
            print(f"✅ Fixture {fixture_id} tiene odds")
            print(f"   Bookmakers: {len(odds_item.get('bookmakers', []))}")
            
            # Mostrar primer bookmaker
            if odds_item.get('bookmakers'):
                first_bm = odds_item['bookmakers'][0]
                print(f"   Primer bookmaker: {first_bm.get('name')}")
                print(f"   Bets disponibles: {len(first_bm.get('bets', []))}")
        else:
            print(f"❌ No hay odds para fixture {fixture_id}")
    else:
        print(f"❌ Error: {response_fixture.error}")
    
    print("\n" + "="*80)
    print("CONCLUSIÓN")
    print("="*80)
    print("""
Si el fixture NO aparece en la consulta por liga pero SÍ en la consulta directa,
entonces el problema es que:
1. La API no devuelve todos los fixtures cuando consultas por liga
2. Puede que solo devuelva fixtures con odds de ciertos bookmakers
3. Puede que haya un límite en la respuesta

SOLUCIÓN: Consultar odds por fixture individual en lugar de por liga.
""")
    
    await api_client.close()


if __name__ == '__main__':
    asyncio.run(debug_odds_query())
