#!/usr/bin/env python3
import asyncio, os
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig
load_dotenv()

async def check():
    api_config = APIConfig(api_url=os.getenv('API_URL','https://v3.football.api-sports.io'),api_key=os.getenv('API_KEY',''),connection_timeout=5,read_timeout=30,rate_limit_per_minute=100)
    api = APIClient(api_config)
    
    print("\n=== FIXTURE 1492159 ===\n")
    
    response = await api._make_request(method="GET", endpoint='/fixtures', params={'id': 1492159})
    
    if response.success and response.data:
        fixtures = response.data.get('response', [])
        if fixtures:
            f = fixtures[0]
            print(f"Home: {f['teams']['home']['name']}")
            print(f"Away: {f['teams']['away']['name']}")
            print(f"Liga: {f['league']['name']}")
            print(f"Temporada: {f['league']['season']}")
            print(f"Fecha: {f['fixture']['date']}")
            print(f"Status: {f['fixture']['status']['short']}")
            if f['goals']['home'] is not None:
                print(f"Resultado: {f['goals']['home']}-{f['goals']['away']}")
            else:
                print("Sin resultado aún")
        else:
            print("Fixture no encontrado")
    else:
        print(f"Error: {response.error}")
    
    await api.close()

asyncio.run(check())
