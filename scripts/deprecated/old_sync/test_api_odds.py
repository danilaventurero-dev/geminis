#!/usr/bin/env python3
"""Test directo de API-Football para odds."""

import asyncio
import os
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig

load_dotenv()

async def test():
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    api_client = APIClient(api_config)
    
    try:
        # Test 1: Buscar por fixture ID específico (Liga Argentina)
        print(f"\n{'='*80}")
        print("TEST 1: Buscar odds por fixture ID (Liga Argentina)")
        print(f"{'='*80}\n")
        
        response = await api_client._make_request(
            method="GET",
            endpoint='/odds',
            params={
                'fixture': 40504876  # Defensa y Justicia vs Central Córdoba
            }
        )
        
        if response.success:
            data = response.data.get('response', [])
            print(f"Resultados: {len(data)}")
            if data:
                print(f"Fixture: {data[0]['fixture']['id']}")
                print(f"Bookmakers: {len(data[0].get('bookmakers', []))}")
            else:
                print("❌ No hay odds para este fixture")
        else:
            print(f"❌ Error: {response.error}")
        
        # Test 2: Buscar por fixture ID (Brasileirão)
        print(f"\n{'='*80}")
        print("TEST 2: Buscar odds por fixture ID (Brasileirão)")
        print(f"{'='*80}\n")
        
        response = await api_client._make_request(
            method="GET",
            endpoint='/odds',
            params={
                'fixture': 35456182  # Remo vs Fluminense
            }
        )
        
        if response.success:
            data = response.data.get('response', [])
            print(f"Resultados: {len(data)}")
            if data:
                print(f"Fixture: {data[0]['fixture']['id']}")
                print(f"Bookmakers: {len(data[0].get('bookmakers', []))}")
            else:
                print("❌ No hay odds para este fixture")
        else:
            print(f"❌ Error: {response.error}")
        
        # Test 3: Buscar por league 128 (Liga Argentina real)
        print(f"\n{'='*80}")
        print("TEST 3: Buscar odds por league 128 (Liga Argentina)")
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
            data = response.data.get('response', [])
            print(f"Resultados: {len(data)}")
            if data:
                print(f"Primeros 3 fixtures:")
                for item in data[:3]:
                    print(f"  - Fixture {item['fixture']['id']}: {item['league']['name']}")
        else:
            print(f"❌ Error: {response.error}")
        
        # Test 4: Buscar por league 71 (Brasileirão Serie A)
        print(f"\n{'='*80}")
        print("TEST 4: Buscar odds por league 71 (Brasileirão Serie A)")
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
            data = response.data.get('response', [])
            print(f"Resultados: {len(data)}")
            if data:
                print(f"Primeros 3 fixtures:")
                for item in data[:3]:
                    print(f"  - Fixture {item['fixture']['id']}: {item['league']['name']}")
        else:
            print(f"❌ Error: {response.error}")
    
    finally:
        await api_client.close()

if __name__ == '__main__':
    asyncio.run(test())
