#!/usr/bin/env python3
"""Actualizar resultados de partidos de Champions League."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def update_champions():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig, APIConfig
    from src.api_client import APIClient
    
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
    
    print("Actualizando resultados de Champions League...")
    print("="*80)
    
    # Obtener fixtures de hoy de Champions
    response = await api.get_fixtures(
        league_id=2,
        season=2026,
        from_date='2026-03-10',
        to_date='2026-03-10'
    )
    
    if not response.success or not response.data:
        print("✗ No se pudieron obtener los resultados")
        await db.close()
        return
    
    fixtures = response.data.get('response', [])
    print(f"✓ {len(fixtures)} partidos encontrados\n")
    
    async with db._get_session() as session:
        for fixture in fixtures:
            home_team = fixture['teams']['home']['name']
            away_team = fixture['teams']['away']['name']
            status = fixture['fixture']['status']['short']
            home_goals = fixture['goals']['home']
            away_goals = fixture['goals']['away']
            
            print(f"{home_team} vs {away_team}")
            print(f"  Status: {status}")
            
            if status == 'FT' and home_goals is not None and away_goals is not None:
                print(f"  Resultado: {home_goals}-{away_goals}")
                
                # Actualizar en la DB
                query = text("""
                    UPDATE matches
                    SET status = :status,
                        home_goals = :home_goals,
                        away_goals = :away_goals
                    WHERE home_team = :home_team
                    AND away_team = :away_team
                    AND fecha::date = '2026-03-10'
                """)
                
                await session.execute(query, {
                    'status': status,
                    'home_goals': home_goals,
                    'away_goals': away_goals,
                    'home_team': home_team,
                    'away_team': away_team
                })
                
                print(f"  ✓ Actualizado en DB")
            else:
                print(f"  ⏳ Partido no finalizado")
            
            print()
        
        await session.commit()
    
    await db.close()
    print("✓ Actualización completada")

if __name__ == "__main__":
    asyncio.run(update_champions())
