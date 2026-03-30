#!/usr/bin/env python3
"""Debug API response para ver qué devuelve exactamente."""

import asyncio
import os
import json
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig

load_dotenv()

async def debug_api():
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    api_client = APIClient(api_config)
    
    try:
        # Test con Liga Argentina
        print(f"\n{'='*80}")
        print("TEST: Liga Argentina (league=128, season=2026)")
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
            print(f"Status: SUCCESS")
            print(f"Results: {data.get('results', 0)}")
            print(f"Response length: {len(data.get('response', []))}")
            
            if data.get('response'):
                print(f"\nPrimeros 3 fixtures con odds:\n")
                for i, item in enumerate(data['response'][:3]):
                    fixture = item['fixture']
                    league = item['league']
                    bookmakers = item.get('bookmakers', [])
                    
                    print(f"{i+1}. Fixture ID: {fixture['id']}")
                    print(f"   {fixture.get('date', 'N/A')}")
                    print(f"   Liga: {league.get('name', 'N/A')}")
                    print(f"   Bookmakers: {len(bookmakers)}")
                    print()
            else:
                print("\n⚠️  Response vacío")
                print(f"\nResponse completo:")
                print(json.dumps(data, indent=2))
        else:
            print(f"Status: ERROR")
            print(f"Error: {response.error}")
        
        # Test con Brasileirão
        print(f"\n{'='*80}")
        print("TEST: Brasileirão (league=71, season=2026)")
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
            print(f"Status: SUCCESS")
            print(f"Results: {data.get('results', 0)}")
            print(f"Response length: {len(data.get('response', []))}")
            
            if data.get('response'):
                print(f"\nPrimeros 3 fixtures con odds:\n")
                for i, item in enumerate(data['response'][:3]):
                    fixture = item['fixture']
                    league = item['league']
                    bookmakers = item.get('bookmakers', [])
                    
                    print(f"{i+1}. Fixture ID: {fixture['id']}")
                    print(f"   {fixture.get('date', 'N/A')}")
                    print(f"   Liga: {league.get('name', 'N/A')}")
                    print(f"   Bookmakers: {len(bookmakers)}")
                    print()
            else:
                print("\n⚠️  Response vacío")
                print(f"\nResponse completo:")
                print(json.dumps(data, indent=2))
        else:
            print(f"Status: ERROR")
            print(f"Error: {response.error}")
        
        # Test directo con fixture ID
        print(f"\n{'='*80}")
        print("TEST: Fixture específico (fixture=1491961 - Huracan vs River)")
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
            print(f"Status: SUCCESS")
            print(f"Results: {data.get('results', 0)}")
            
            if data.get('response'):
                item = data['response'][0]
                fixture = item['fixture']
                bookmakers = item.get('bookmakers', [])
                
                print(f"\nFixture ID: {fixture['id']}")
                print(f"Date: {fixture.get('date', 'N/A')}")
                print(f"Bookmakers: {len(bookmakers)}")
                
                if bookmakers:
                    print(f"\nBookmakers disponibles:")
                    for bm in bookmakers[:5]:
                        print(f"  - {bm.get('name', 'N/A')}")
            else:
                print("\n⚠️  Response vacío")
                print(f"\nResponse completo:")
                print(json.dumps(data, indent=2))
        else:
            print(f"Status: ERROR")
            print(f"Error: {response.error}")
    
    finally:
        await api_client.close()

if __name__ == '__main__':
    asyncio.run(debug_api())
