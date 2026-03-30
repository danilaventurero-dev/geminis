#!/usr/bin/env python3
"""Buscar fechas con partidos de Champions en 2024."""

import asyncio
import os
from datetime import date, timedelta
from dotenv import load_dotenv

load_dotenv()

async def find_dates():
    from src.api_client import APIClient
    from src.config_models import APIConfig
    
    api_config = APIConfig(
        api_url=os.getenv('API_URL', 'https://v3.football.api-sports.io'),
        api_key=os.getenv('API_KEY', ''),
        connection_timeout=int(os.getenv('API_CONNECT_TIMEOUT', 5)),
        read_timeout=int(os.getenv('API_READ_TIMEOUT', 30)),
        max_retries=int(os.getenv('MAX_RETRIES', 5)),
        rate_limit_per_minute=int(os.getenv('API_RATE_LIMIT', 100))
    )
    
    api = APIClient(api_config)
    
    print('\n' + '='*80)
    print('BUSCANDO FECHAS CON PARTIDOS DE CHAMPIONS EN 2024')
    print('='*80 + '\n')
    
    # Probar fechas típicas de Champions (martes/miércoles)
    test_dates = [
        '2024-03-05',  # Martes
        '2024-03-06',  # Miércoles
        '2024-03-12',  # Martes
        '2024-03-13',  # Miércoles
        '2024-04-09',  # Martes
        '2024-04-10',  # Miércoles
        '2024-04-16',  # Martes
        '2024-04-17',  # Miércoles
    ]
    
    for test_date in test_dates:
        print(f'Probando {test_date}...')
        
        response = await api.get_fixtures(
            league_id=2,
            season=2024,
            from_date=test_date,
            to_date=test_date
        )
        
        if response.success and response.data:
            fixtures = response.data.get('response', [])
            
            if fixtures:
                print(f'  ✓ {len(fixtures)} partidos encontrados!\n')
                
                for fixture in fixtures:
                    home_team = fixture['teams']['home']['name']
                    away_team = fixture['teams']['away']['name']
                    status = fixture['fixture']['status']['short']
                    home_goals = fixture['goals']['home']
                    away_goals = fixture['goals']['away']
                    
                    if status == 'FT' and home_goals is not None:
                        print(f'    {home_team} {home_goals}-{away_goals} {away_team} (FT)')
                    else:
                        print(f'    {home_team} vs {away_team} ({status})')
                
                print(f'\n✓ Usar fecha: {test_date}')
                return test_date
            else:
                print(f'  - No hay partidos')
        else:
            print(f'  - Error en API')
        
        # Pequeña pausa entre requests
        await asyncio.sleep(0.5)
    
    print('\n⚠️  No se encontraron partidos en las fechas probadas')
    print('Nota: Champions League 2023-2024 terminó en junio 2024')
    print('      Champions League 2024-2025 comenzó en septiembre 2024')
    
    return None

if __name__ == "__main__":
    asyncio.run(find_dates())
