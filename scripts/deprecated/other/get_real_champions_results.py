#!/usr/bin/env python3
"""
Obtener resultados REALES de Champions League de una fecha específica.
"""

import asyncio
import os
from datetime import date
from dotenv import load_dotenv

load_dotenv()

async def get_real_results():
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
    print('OBTENIENDO RESULTADOS REALES DE CHAMPIONS LEAGUE')
    print('='*80 + '\n')
    
    # Probar con una fecha real de 2024
    # Por ejemplo: 10 de marzo de 2024 (si hubo Champions ese día)
    test_date = '2024-03-10'
    
    print(f'Consultando API-Football para fecha: {test_date}')
    print(f'Liga: UEFA Champions League (ID: 2)')
    print()
    
    response = await api.get_fixtures(
        league_id=2,
        season=2024,
        from_date=test_date,
        to_date=test_date
    )
    
    if not response.success:
        print(f'✗ Error en la API: {response.error}')
        return
    
    if not response.data:
        print('✗ No hay datos en la respuesta')
        return
    
    fixtures = response.data.get('response', [])
    
    if not fixtures:
        print(f'⏳ No hay partidos de Champions el {test_date}')
        print('\nProbando con otra fecha...')
        
        # Probar con 12 de marzo de 2024
        test_date = '2024-03-12'
        print(f'\nConsultando fecha: {test_date}')
        
        response = await api.get_fixtures(
            league_id=2,
            season=2024,
            from_date=test_date,
            to_date=test_date
        )
        
        if response.success and response.data:
            fixtures = response.data.get('response', [])
    
    if not fixtures:
        print('⏳ No se encontraron partidos en las fechas probadas')
        print('\nNOTA: Para obtener resultados automáticamente en producción:')
        print('1. El sistema debe trabajar con fechas reales (2024-2025)')
        print('2. Las APIs solo tienen datos de temporadas actuales')
        print('3. Para testing con fechas simuladas, usa simulate_champions_results.py')
        return
    
    print(f'\n✓ {len(fixtures)} partidos encontrados:\n')
    
    for fixture in fixtures:
        home_team = fixture['teams']['home']['name']
        away_team = fixture['teams']['away']['name']
        status = fixture['fixture']['status']['short']
        home_goals = fixture['goals']['home']
        away_goals = fixture['goals']['away']
        
        if status == 'FT' and home_goals is not None:
            print(f'✓ {home_team} {home_goals}-{away_goals} {away_team} (FT)')
        elif status in ('1H', '2H', 'HT'):
            print(f'⚽ {home_team} vs {away_team} ({status})')
        else:
            print(f'⏳ {home_team} vs {away_team} ({status})')
    
    print('\n' + '='*80)
    print('CONCLUSIÓN')
    print('='*80)
    print('\nPara que el sistema obtenga resultados automáticamente:')
    print('1. Debe trabajar con fechas reales (2024-2025)')
    print('2. O configurar el sistema para consultar fechas reales en las APIs')
    print('3. Para testing con fecha 2026, usar scripts de simulación')
    print()

if __name__ == "__main__":
    asyncio.run(get_real_results())
