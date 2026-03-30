#!/usr/bin/env python3
"""Verificar temporada de un fixture en API-Football."""

import asyncio
import os
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig

load_dotenv()


async def verify():
    api_config = APIConfig(
        api_url=os.getenv('API_URL', 'https://v3.football.api-sports.io'),
        api_key=os.getenv('API_KEY', ''),
        connection_timeout=5,
        read_timeout=30,
        rate_limit_per_minute=30
    )
    
    api = APIClient(api_config)
    
    fixture_id = 540637
    
    print(f"\n{'='*80}")
    print(f"VERIFICANDO FIXTURE {fixture_id}")
    print(f"{'='*80}\n")
    
    # Consultar fixture directamente por ID
    response = await api._make_request(
        method="GET",
        endpoint='/fixtures',
        params={'id': fixture_id}
    )
    
    if response.success and response.data:
        fixtures = response.data.get('response', [])
        
        if fixtures:
            fixture = fixtures[0]
            
            print(f"Fixture ID: {fixture['fixture']['id']}")
            print(f"Home: {fixture['teams']['home']['name']}")
            print(f"Away: {fixture['teams']['away']['name']}")
            print(f"Liga: {fixture['league']['name']}")
            print(f"Temporada: {fixture['league']['season']}")  # ← CLAVE
            print(f"Fecha: {fixture['fixture']['date']}")
            print(f"Round: {fixture['league']['round']}")
            print(f"Status: {fixture['fixture']['status']['short']}")
            print()
        else:
            print("Fixture no encontrado")
    else:
        print(f"Error: {response.error}")
    
    await api.close()


if __name__ == "__main__":
    asyncio.run(verify())
