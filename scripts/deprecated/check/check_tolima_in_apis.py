#!/usr/bin/env python3
"""
Verificar si Deportes Tolima existe en las APIs que usamos.
"""

import asyncio
import os
from dotenv import load_dotenv

load_dotenv()


async def check_api_football():
    """Buscar Deportes Tolima en API-Football."""
    from src.api_client import APIClient
    from src.config_models import APIConfig
    
    api_key = os.getenv('API_FOOTBALL_KEY')
    
    if not api_key:
        print("❌ API_FOOTBALL_KEY no configurada\n")
        return
    
    print("="*80)
    print("BUSCANDO EN API-FOOTBALL")
    print("="*80 + "\n")
    
    api_config = APIConfig(
        api_key=api_key,
        base_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    api_client = APIClient(api_config)
    
    try:
        # Buscar equipo por nombre
        print("Buscando 'Tolima' en equipos...\n")
        
        response = await api_client._make_request(
            endpoint='/teams',
            params={'search': 'Tolima'}
        )
        
        if response.success and response.data:
            teams = response.data.get('response', [])
            
            if teams:
                print(f"✓ Encontrados {len(teams)} equipo(s):\n")
                for team in teams:
                    team_info = team['team']
                    venue = team['venue']
                    print(f"  Nombre: {team_info['name']}")
                    print(f"  ID: {team_info['id']}")
                    print(f"  País: {team_info['country']}")
                    print(f"  Fundado: {team_info.get('founded', 'N/A')}")
                    print(f"  Estadio: {venue.get('name', 'N/A')}")
                    print()
            else:
                print("❌ No se encontró 'Tolima' en API-Football\n")
        else:
            print(f"❌ Error en API-Football: {response.error}\n")
    
    except Exception as e:
        print(f"❌ Error consultando API-Football: {e}\n")
    
    finally:
        await api_client.close()


async def check_the_odds_api():
    """Buscar Deportes Tolima en The Odds API."""
    import httpx
    
    api_key = os.getenv('THE_ODDS_API_KEY')
    
    if not api_key:
        print("❌ THE_ODDS_API_KEY no configurada\n")
        return
    
    print("="*80)
    print("BUSCANDO EN THE ODDS API")
    print("="*80 + "\n")
    
    async with httpx.AsyncClient() as client:
        try:
            # Obtener deportes disponibles
            url = "https://api.the-odds-api.com/v4/sports"
            params = {'apiKey': api_key}
            
            response = await client.get(url, params=params)
            
            if response.status_code == 200:
                sports = response.json()
                
                # Buscar deportes de fútbol sudamericano
                relevant_sports = [
                    s for s in sports 
                    if 'soccer' in s.get('key', '').lower() 
                    and any(region in s.get('key', '').lower() 
                           for region in ['conmebol', 'colombia', 'libertadores'])
                ]
                
                if relevant_sports:
                    print(f"✓ Deportes sudamericanos encontrados:\n")
                    for sport in relevant_sports:
                        print(f"  - {sport['title']} (key: {sport['key']})")
                    print()
                    
                    # Buscar partidos en cada deporte
                    for sport in relevant_sports:
                        sport_key = sport['key']
                        odds_url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds"
                        odds_params = {
                            'apiKey': api_key,
                            'regions': 'us,uk,eu',
                            'markets': 'totals',
                            'oddsFormat': 'decimal'
                        }
                        
                        odds_response = await client.get(odds_url, params=odds_params)
                        
                        if odds_response.status_code == 200:
                            events = odds_response.json()
                            
                            # Buscar Tolima en los eventos
                            tolima_events = [
                                e for e in events 
                                if 'tolima' in e.get('home_team', '').lower() 
                                or 'tolima' in e.get('away_team', '').lower()
                            ]
                            
                            if tolima_events:
                                print(f"\n  ✓ Partidos de Tolima en {sport['title']}:")
                                for event in tolima_events:
                                    print(f"    {event['home_team']} vs {event['away_team']}")
                                    print(f"    Fecha: {event['commence_time']}")
                else:
                    print("❌ No se encontraron deportes sudamericanos relevantes\n")
                    
                    # Mostrar todos los deportes de fútbol
                    soccer_sports = [s for s in sports if 'soccer' in s.get('key', '').lower()]
                    if soccer_sports:
                        print("Deportes de fútbol disponibles:")
                        for sport in soccer_sports[:10]:
                            print(f"  - {sport['title']} (key: {sport['key']})")
            else:
                print(f"❌ Error en The Odds API: {response.status_code}\n")
        
        except Exception as e:
            print(f"❌ Error consultando The Odds API: {e}\n")


async def main():
    print("\n" + "="*80)
    print("VERIFICAR DEPORTES TOLIMA EN APIS")
    print("="*80 + "\n")
    
    await check_api_football()
    await check_the_odds_api()
    
    print("="*80)
    print("VERIFICACIÓN COMPLETADA")
    print("="*80 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
