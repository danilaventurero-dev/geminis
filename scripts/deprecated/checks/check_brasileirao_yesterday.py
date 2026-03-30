#!/usr/bin/env python3
import asyncio, os
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig
load_dotenv()

async def check():
    api_config = APIConfig(api_url=os.getenv('API_URL','https://v3.football.api-sports.io'),api_key=os.getenv('API_KEY',''),connection_timeout=5,read_timeout=30,rate_limit_per_minute=100)
    api = APIClient(api_config)
    
    print("\n=== BRASILEIRÃO 2026-03-12 ===\n")
    
    response = await api.get_fixtures(league_id=71, season=2025, from_date='2026-03-12', to_date='2026-03-12')
    
    if response.success and response.data:
        fixtures = response.data.get('response', [])
        print(f"Total: {len(fixtures)} partidos\n")
        
        for f in fixtures:
            home = f['teams']['home']['name']
            away = f['teams']['away']['name']
            fid = f['fixture']['id']
            status = f['fixture']['status']['short']
            hg = f['goals']['home']
            ag = f['goals']['away']
            date = f['fixture']['date']
            
            print(f"{home} vs {away}")
            print(f"  ID: {fid}")
            print(f"  Status: {status}")
            print(f"  Fecha: {date}")
            if hg is not None:
                print(f"  Resultado: {hg}-{ag}")
            print()
            
            if fid == 1492159:
                print("  *** ESTE ES EL PARTIDO DEL PICK PENDIENTE ***\n")
    else:
        print(f"Error: {response.error}")
    
    await api.close()

asyncio.run(check())
