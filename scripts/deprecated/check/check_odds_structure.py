#!/usr/bin/env python3
"""Verificar estructura de datos de odds."""

import asyncio
import os
import json
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig
from datetime import date

load_dotenv()

async def main():
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    api_client = APIClient(api_config)
    
    try:
        # Obtener un fixture
        response = await api_client.get_fixtures(
            league_id=3,  # Europa League
            season=2025
        )
        
        if response.success and response.data:
            fixtures = response.data.get('response', [])
            
            if fixtures:
                fixture_id = fixtures[0]['fixture']['id']
                print(f"Fixture ID: {fixture_id}")
                
                # Obtener odds
                odds_response = await api_client.get_fixture_odds(fixture_id)
                
                if odds_response.success and odds_response.data:
                    odds_data = odds_response.data.get('response', [])
                    
                    if odds_data:
                        # Guardar estructura completa
                        with open('odds_structure.json', 'w', encoding='utf-8') as f:
                            json.dump(odds_data, f, indent=2, ensure_ascii=False)
                        
                        print("\n✓ Estructura guardada en 'odds_structure.json'")
                        print(f"\nPrimeras claves del primer elemento:")
                        print(json.dumps(list(odds_data[0].keys()), indent=2))
                        
                        print(f"\nEstructura completa del primer bookmaker:")
                        print(json.dumps(odds_data[0], indent=2)[:500])
    
    finally:
        await api_client.close()

if __name__ == "__main__":
    asyncio.run(main())
