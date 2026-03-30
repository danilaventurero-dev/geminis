#!/usr/bin/env python3
"""Test para ver qué devuelve la API con diferentes parámetros."""

import asyncio
import os
from datetime import datetime, timezone
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig

load_dotenv()

async def test_odds():
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    api_client = APIClient(api_config)
    
    try:
        # Test 1: Liga Argentina con season 2025 (INCORRECTO)
        print(f"\n{'='*80}")
        print("TEST 1: Liga Argentina (league=128, season=2025) - INCORRECTO")
        print(f"{'='*80}\n")
        
        response = await api_client._make_request(
            method="GET",
            endpoint='/odds',
            params={
                'league': 128,
                'season': 2025
            }
        )
        
        if response.success:
            data = response.data
            print(f"Results: {data.get('results', 0)}")
            
            if data.get('response'):
                print(f"\nPrimeros 3 fixtures:")
                for i, item in enumerate(data['response'][:3]):
                    fixture = item['fixture']
                    print(f"{i+1}. Fixture {fixture['id']}: {fixture.get('date', 'N/A')}")
            else:
                print("⚠️  Sin resultados")
        else:
            print(f"ERROR: {response.error}")
        
        # Test 2: Liga Argentina con season 2026 (CORRECTO)
        print(f"\n{'='*80}")
        print("TEST 2: Liga Argentina (league=128, season=2026) - CORRECTO")
        print(f"{'='*80}\n")
        
        response = await api_client._make_request(
            method="GET",
            endpoint='/odds',
            params={
                'league': 128,
                'season': 2026
            }
        )
        
        if response.success:
            data = response.data
            print(f"Results: {data.get('results', 0)}")
            
            if data.get('response'):
                print(f"\nTodos los fixtures con odds:")
                for i, item in enumerate(data['response']):
                    fixture = item['fixture']
                    bookmakers = item.get('bookmakers', [])
                    print(f"{i+1}. Fixture {fixture['id']}: {fixture.get('date', 'N/A')} - {len(bookmakers)} bookmakers")
                
                # Buscar específicamente el fixture 1491961
                print(f"\n{'='*40}")
                print("Buscando fixture 1491961 (Huracan vs River)...")
                found = False
                for item in data['response']:
                    if item['fixture']['id'] == 1491961:
                        found = True
                        bookmakers = item.get('bookmakers', [])
                        print(f"✓ ENCONTRADO! {len(bookmakers)} bookmakers disponibles")
                        break
                
                if not found:
                    print("✗ NO ENCONTRADO en la respuesta")
            else:
                print("⚠️  Sin resultados")
        else:
            print(f"ERROR: {response.error}")
        
        # Test 3: Brasileirão con season 2026
        print(f"\n{'='*80}")
        print("TEST 3: Brasileirão (league=71, season=2026)")
        print(f"{'='*80}\n")
        
        response = await api_client._make_request(
            method="GET",
            endpoint='/odds',
            params={
                'league': 71,
                'season': 2026
            }
        )
        
        if response.success:
            data = response.data
            print(f"Results: {data.get('results', 0)}")
            
            if data.get('response'):
                print(f"\nTodos los fixtures con odds:")
                for i, item in enumerate(data['response']):
                    fixture = item['fixture']
                    bookmakers = item.get('bookmakers', [])
                    print(f"{i+1}. Fixture {fixture['id']}: {fixture.get('date', 'N/A')} - {len(bookmakers)} bookmakers")
                
                # Buscar fixtures de hoy
                print(f"\n{'='*40}")
                print("Buscando fixtures 1492159, 1492158, 1492155...")
                target_fixtures = [1492159, 1492158, 1492155]
                for target_id in target_fixtures:
                    found = False
                    for item in data['response']:
                        if item['fixture']['id'] == target_id:
                            found = True
                            bookmakers = item.get('bookmakers', [])
                            print(f"✓ Fixture {target_id}: {len(bookmakers)} bookmakers")
                            break
                    
                    if not found:
                        print(f"✗ Fixture {target_id}: NO ENCONTRADO")
            else:
                print("⚠️  Sin resultados")
        else:
            print(f"ERROR: {response.error}")
        
        # Test 4: Consulta directa por fixture ID
        print(f"\n{'='*80}")
        print("TEST 4: Consulta directa por fixture ID (1491961)")
        print(f"{'='*80}\n")
        
        response = await api_client._make_request(
            method="GET",
            endpoint='/odds',
            params={
                'fixture': 1491961
            }
        )
        
        if response.success:
            data = response.data
            print(f"Results: {data.get('results', 0)}")
            
            if data.get('response'):
                item = data['response'][0]
                fixture = item['fixture']
                bookmakers = item.get('bookmakers', [])
                print(f"\nFixture {fixture['id']}: {fixture.get('date', 'N/A')}")
                print(f"Bookmakers: {len(bookmakers)}")
                
                if bookmakers:
                    print(f"\nBookmakers:")
                    for bm in bookmakers[:5]:
                        print(f"  - {bm.get('name', 'N/A')}")
            else:
                print("⚠️  Sin resultados")
        else:
            print(f"ERROR: {response.error}")
    
    finally:
        await api_client.close()

if __name__ == '__main__':
    asyncio.run(test_odds())
