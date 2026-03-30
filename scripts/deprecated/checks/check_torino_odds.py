#!/usr/bin/env python3
"""Verificar si Torino vs Parma tiene odds en API-Football."""

import asyncio
import os
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig

load_dotenv()


async def check():
    api_config = APIConfig(
        api_url=os.getenv('API_URL', 'https://v3.football.api-sports.io'),
        api_key=os.getenv('API_KEY', ''),
        connection_timeout=5,
        read_timeout=30,
        rate_limit_per_minute=30
    )
    
    api = APIClient(api_config)
    
    fixture_id = 537096
    
    print(f"\n{'='*80}")
    print(f"VERIFICANDO FIXTURE {fixture_id} (Torino vs Parma)")
    print(f"{'='*80}\n")
    
    # 1. Verificar datos del fixture
    print("1. DATOS DEL FIXTURE:")
    print("-" * 80)
    response = await api._make_request(
        method="GET",
        endpoint='/fixtures',
        params={'id': fixture_id}
    )
    
    if response.success and response.data:
        fixtures = response.data.get('response', [])
        
        if fixtures:
            fixture = fixtures[0]
            
            print(f"  Fixture ID: {fixture['fixture']['id']}")
            print(f"  Home: {fixture['teams']['home']['name']}")
            print(f"  Away: {fixture['teams']['away']['name']}")
            print(f"  Liga: {fixture['league']['name']}")
            print(f"  Temporada: {fixture['league']['season']}")
            print(f"  Fecha: {fixture['fixture']['date']}")
            print(f"  Status: {fixture['fixture']['status']['short']}")
            print()
        else:
            print("  Fixture no encontrado")
            await api.close()
            return
    else:
        print(f"  Error: {response.error}")
        await api.close()
        return
    
    # 2. Verificar odds del fixture
    print("2. ODDS DEL FIXTURE:")
    print("-" * 80)
    response = await api._make_request(
        method="GET",
        endpoint='/odds',
        params={'fixture': fixture_id}
    )
    
    if response.success and response.data:
        odds_list = response.data.get('response', [])
        
        if odds_list:
            print(f"  ✓ {len(odds_list)} registros de odds encontrados")
            
            for odds_item in odds_list:
                bookmakers = odds_item.get('bookmakers', [])
                print(f"\n  Bookmakers disponibles: {len(bookmakers)}")
                
                for bookmaker in bookmakers[:3]:  # Mostrar primeros 3
                    print(f"    - {bookmaker['name']}: {len(bookmaker.get('bets', []))} tipos de apuestas")
                
                # Buscar totales
                for bookmaker in bookmakers:
                    for bet in bookmaker.get('bets', []):
                        if bet['name'] == 'Goals Over/Under':
                            print(f"\n  ✓ Encontrado 'Goals Over/Under' en {bookmaker['name']}")
                            print(f"    Líneas disponibles: {len(bet.get('values', []))}")
                            for value in bet.get('values', [])[:3]:
                                print(f"      - {value['value']}: Over {value.get('odd')} / Under {value.get('odd')}")
                            break
                    else:
                        continue
                    break
        else:
            print("  ❌ No hay odds disponibles para este fixture")
    else:
        print(f"  Error: {response.error}")
    
    # 3. Verificar odds por liga (Serie A)
    print(f"\n3. ODDS DE SERIE A (Liga 135, Season 2025):")
    print("-" * 80)
    response = await api._make_request(
        method="GET",
        endpoint='/odds',
        params={
            'league': 135,
            'season': 2025,
            'page': 1
        }
    )
    
    if response.success and response.data:
        paging = response.data.get('paging', {})
        odds_list = response.data.get('response', [])
        
        print(f"  Página 1/{paging.get('total', 1)}: {len(odds_list)} fixtures con odds")
        
        # Buscar nuestro fixture
        found = False
        for odds_item in odds_list:
            if odds_item['fixture']['id'] == fixture_id:
                print(f"  ✓ Fixture {fixture_id} encontrado en página 1")
                found = True
                break
        
        if not found:
            print(f"  ⚠️  Fixture {fixture_id} NO está en página 1")
            print(f"  Total de páginas: {paging.get('total', 1)}")
    else:
        print(f"  Error: {response.error}")
    
    print()
    await api.close()


if __name__ == "__main__":
    asyncio.run(check())
