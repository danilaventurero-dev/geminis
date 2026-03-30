#!/usr/bin/env python3
"""Sincronizar resultados de partidos de hoy desde API-Football."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def sync_results():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig, APIConfig
    from src.api_client import APIClient
    from datetime import date
    
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    api_config = APIConfig(
        api_url=os.getenv('API_URL', 'https://v3.football.api-sports.io'),
        api_key=os.getenv('API_KEY', ''),
        connection_timeout=int(os.getenv('API_CONNECT_TIMEOUT', 5)),
        read_timeout=int(os.getenv('API_READ_TIMEOUT', 30)),
        max_retries=int(os.getenv('MAX_RETRIES', 5)),
        rate_limit_per_minute=int(os.getenv('API_RATE_LIMIT', 100))
    )
    
    db = DatabaseManager(db_config)
    api = APIClient(api_config)
    
    await db.initialize()
    
    print("="*80)
    print("SINCRONIZANDO RESULTADOS DE PARTIDOS DE HOY")
    print("="*80)
    
    today = date.today()
    
    # Ligas a sincronizar (solo las que tienen API-Football)
    leagues_to_sync = {
        'UEFA Champions League': 2,
        'La Liga': 140,
        'Premier League': 39,
        'Bundesliga': 78,
        'Serie A': 135
    }
    
    total_updated = 0
    
    for league_name, league_id in leagues_to_sync.items():
        print(f"\n{league_name}...")
        
        response = await api.get_fixtures(
            league_id=league_id,
            season=2026,
            from_date=str(today),
            to_date=str(today)
        )
        
        if not response.success or not response.data:
            print(f"  ⏳ Sin datos")
            continue
        
        fixtures = response.data.get('response', [])
        
        if not fixtures:
            print(f"  ⏳ No hay partidos hoy")
            continue
        
        print(f"  ✓ {len(fixtures)} partidos encontrados")
        
        async with db._get_session() as session:
            for fixture in fixtures:
                home_team = fixture['teams']['home']['name']
                away_team = fixture['teams']['away']['name']
                status = fixture['fixture']['status']['short']
                home_goals = fixture['goals']['home']
                away_goals = fixture['goals']['away']
                
                # Actualizar en la DB
                query = text("""
                    UPDATE matches
                    SET status = :status,
                        home_goals = :home_goals,
                        away_goals = :away_goals
                    WHERE home_team = :home_team
                    AND away_team = :away_team
                    AND fecha::date = :today
                    AND league_name = :league_name
                """)
                
                result = await session.execute(query, {
                    'status': status,
                    'home_goals': home_goals,
                    'away_goals': away_goals,
                    'home_team': home_team,
                    'away_team': away_team,
                    'today': today,
                    'league_name': league_name
                })
                
                if result.rowcount > 0:
                    if status == 'FT' and home_goals is not None:
                        print(f"    ✓ {home_team} {home_goals}-{away_goals} {away_team} (FT)")
                        total_updated += 1
                    elif status in ('1H', '2H', 'HT'):
                        print(f"    ⚽ {home_team} vs {away_team} ({status})")
                    else:
                        print(f"    ⏳ {home_team} vs {away_team} ({status})")
            
            await session.commit()
    
    await db.close()
    
    print(f"\n{'='*80}")
    print(f"✓ {total_updated} partidos finalizados actualizados")
    print(f"{'='*80}\n")

if __name__ == "__main__":
    asyncio.run(sync_results())
