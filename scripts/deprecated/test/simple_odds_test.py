#!/usr/bin/env python3
import asyncio
import os
import json
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig

load_dotenv()

async def main():
    api = APIClient(APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    ))
    
    try:
        # Obtener odds de una liga completa
        print("Obteniendo odds de Europa League...")
        r = await api._make_request('GET', '/odds', {
            'league': 3,
            'season': 2025
        })
        
        if r.success and r.data:
            odds_list = r.data.get('response', [])
            print(f"Total odds encontrados: {len(odds_list)}")
            
            if odds_list:
                # Guardar primer elemento
                with open('odds_sample.json', 'w', encoding='utf-8') as f:
                    json.dump(odds_list[0], f, indent=2, ensure_ascii=False)
                
                print("\n✓ Muestra guardada en odds_sample.json")
                print(f"\nClaves del primer elemento:")
                for key in odds_list[0].keys():
                    print(f"  - {key}")
        else:
            print(f"Error: {r.error}")
    
    finally:
        await api.close()

if __name__ == "__main__":
    asyncio.run(main())
