#!/usr/bin/env python3
"""
Verificar si el partido Torino vs Parma existe en API-Football.
"""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

async def check_torino_parma():
    from src.api_client import APIClient
    from src.config_models import APIConfig
    from src.timezone_utils import get_chile_today
    
    api_config = APIConfig(
        api_url=os.getenv('API_URL', 'https://v3.football.api-sports.io'),
        api_key=os.getenv('API_KEY', ''),
        connection_timeout=int(os.getenv('API_CONNECT_TIMEOUT', 5)),
        read_timeout=int(os.getenv('API_READ_TIMEOUT', 30)),
        max_retries=int(os.getenv('MAX_RETRIES', 5)),
        rate_limit_per_minute=int(os.getenv('API_RATE_LIMIT', 100))
    )
    
    api = APIClient(api_config)
    
    today_chile = get_chile_today()
    
    print(f"\n{'='*80}")
    print(f"VERIFICANDO TORINO VS PARMA EN API-FOOTBALL")
    print(f"{'='*80}\n")
    print(f"Fecha Chile: {today_chile}\n")
    
    # Serie A = 135, Season = 2025
    print("Consultando fixtures de Serie A para hoy...")
    
    response = await api.get_fixtures(
        league_id=135,
        season=2025,
        from_date=str(today_chile),
        to_date=str(today_chile)
    )
    
    if not response.success:
        print(f"❌ Error: {response.error}")
        await api.close()
        return
    
    if not response.data:
        print("❌ Sin datos de la API")
        await api.close()
        return
    
    fixtures = response.data.get('response', [])
    
    print(f"✓ {len(fixtures)} fixtures encontrados en Serie A para hoy\n")
    
    torino_parma = None
    
    for fixture in fixtures:
        home = fixture['teams']['home']['name']
        away = fixture['teams']['away']['name']
        fixture_id = fixture['fixture']['id']
        fecha = fixture['fixture']['date']
        status = fixture['fixture']['status']['short']
        season = fixture['league']['season']
        league_id = fixture['league']['id']
        
        print(f"Fixture {fixture_id}: {home} vs {away}")
        print(f"  Fecha: {fecha}")
        print(f"  Status: {status}")
        print(f"  Season: {season}")
        print(f"  League ID: {league_id}")
        
        if 'torino' in home.lower() or 'torino' in away.lower():
            if 'parma' in home.lower() or 'parma' in away.lower():
                torino_parma = fixture
                print(f"  ✓ ENCONTRADO: Torino vs Parma")
        
        print()
    
    if torino_parma:
        print(f"{'='*80}")
        print("PARTIDO ENCONTRADO EN API-FOOTBALL")
        print(f"{'='*80}\n")
        print(f"Fixture ID: {torino_parma['fixture']['id']}")
        print(f"Home: {torino_parma['teams']['home']['name']}")
        print(f"Away: {torino_parma['teams']['away']['name']}")
        print(f"Fecha: {torino_parma['fixture']['date']}")
        print(f"Status: {torino_parma['fixture']['status']['short']}")
        print(f"Season: {torino_parma['league']['season']}")
        print(f"League ID: {torino_parma['league']['id']}")
        print()
        
        # Verificar si está en la DB
        from src.database_manager import DatabaseManager
        from src.config_models import DatabaseConfig
        from sqlalchemy import text
        
        db_config = DatabaseConfig(
            host=os.getenv('DB_HOST', 'localhost'),
            port=int(os.getenv('DB_PORT', 5432)),
            database=os.getenv('DB_NAME', 'sports_betting'),
            user=os.getenv('DB_USER', 'postgres'),
            password=os.getenv('DB_PASSWORD', 'root'),
            min_pool_size=1,
            max_pool_size=5
        )
        
        db = DatabaseManager(db_config)
        await db.initialize()
        
        async with db._get_session() as session:
            query = text("""
                SELECT id, home_team, away_team, fecha, status
                FROM matches
                WHERE external_id = :external_id
            """)
            result = await session.execute(query, {'external_id': torino_parma['fixture']['id']})
            row = result.fetchone()
            
            if row:
                print(f"{'='*80}")
                print("PARTIDO EN BASE DE DATOS")
                print(f"{'='*80}\n")
                print(f"ID: {row[0]}")
                print(f"Partido: {row[1]} vs {row[2]}")
                print(f"Fecha UTC: {row[3]}")
                print(f"Status: {row[4]}")
                print()
            else:
                print(f"{'='*80}")
                print("❌ PARTIDO NO ESTÁ EN LA BASE DE DATOS")
                print(f"{'='*80}\n")
                print("El partido existe en API-Football pero no se sincronizó a la DB.")
                print("Posibles causas:")
                print("  1. No se ejecutó sync_calendars.py para este día")
                print("  2. El partido fue filtrado por validación de temporada")
                print("  3. Error durante la sincronización")
                print()
        
        await db.close()
    else:
        print(f"{'='*80}")
        print("❌ PARTIDO NO ENCONTRADO EN API-FOOTBALL")
        print(f"{'='*80}\n")
        print("El partido Torino vs Parma no está en los fixtures de Serie A para hoy.")
        print("Posibles causas:")
        print("  1. El partido es en otra fecha")
        print("  2. El partido fue pospuesto o cancelado")
        print("  3. Los nombres de equipos son diferentes")
        print()
    
    await api.close()

if __name__ == "__main__":
    asyncio.run(check_torino_parma())
