#!/usr/bin/env python3
"""Verificar qué temporadas están disponibles en la API."""

import asyncio
import os
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig

load_dotenv()

async def check_seasons():
    api_config = APIConfig(
        api_url=os.getenv('API_URL', 'https://v3.football.api-sports.io'),
        api_key=os.getenv('API_KEY', ''),
        connection_timeout=int(os.getenv('API_CONNECT_TIMEOUT', 5)),
        read_timeout=int(os.getenv('API_READ_TIMEOUT', 30)),
        max_retries=int(os.getenv('MAX_RETRIES', 5)),
        rate_limit_per_minute=int(os.getenv('API_RATE_LIMIT', 100))
    )
    
    api_client = APIClient(api_config)
    
    print(f"\n{'='*80}")
    print("VERIFICANDO TEMPORADAS DISPONIBLES EN API-FOOTBALL")
    print(f"{'='*80}\n")
    
    leagues = {
        'Copa Libertadores': 13,
        'Brasileirão Serie A': 71,
        'Liga Profesional Argentina': 128,
        'Primera División Chile': 265
    }
    
    for league_name, league_id in leagues.items():
        print(f"\n{league_name} (ID: {league_id}):")
        print("-" * 80)
        
        # Probar temporadas recientes
        for season in [2026, 2025, 2024]:
            try:
                response = await api_client.get_fixtures(
                    league_id=league_id,
                    season=season
                )
                
                if response.success and response.data:
                    fixtures = response.data.get('response', [])
                    if fixtures:
                        # Contar partidos futuros
                        from datetime import datetime
                        now = datetime.now()
                        future_matches = [f for f in fixtures if datetime.fromisoformat(f['fixture']['date'].replace('Z', '+00:00')) > now]
                        
                        print(f"  ✓ Temporada {season}: {len(fixtures)} partidos ({len(future_matches)} futuros)")
                    else:
                        print(f"  ⚠️  Temporada {season}: Sin fixtures")
                else:
                    print(f"  ✗ Temporada {season}: No disponible")
                    
            except Exception as e:
                print(f"  ✗ Temporada {season}: Error - {e}")
        
        print()
    
    print(f"\n{'='*80}")
    print("NOTA: Cada consulta usa 1 request de API")
    print(f"{'='*80}\n")

if __name__ == "__main__":
    asyncio.run(check_seasons())
