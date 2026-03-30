#!/usr/bin/env python3
import asyncio, os
from datetime import date, timedelta
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from sqlalchemy import text
load_dotenv()

async def test():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    api_config = APIConfig(api_url=os.getenv('API_URL','https://v3.football.api-sports.io'),api_key=os.getenv('API_KEY',''),connection_timeout=5,read_timeout=30,rate_limit_per_minute=100)
    db = DatabaseManager(db_config)
    api = APIClient(api_config)
    await db.initialize()
    
    yesterday = date.today() - timedelta(days=1)
    print(f"\nConference League - {yesterday}\n")
    
    response = await api.get_fixtures(league_id=848, season=2025, from_date=str(yesterday), to_date=str(yesterday))
    
    if response.success and response.data:
        fixtures = response.data.get('response', [])
        print(f"Encontrados {len(fixtures)} partidos\n")
        
        updated = 0
        async with db._get_session() as session:
            for fixture in fixtures:
                home = fixture['teams']['home']['name']
                away = fixture['teams']['away']['name']
                status = fixture['fixture']['status']['short']
                home_goals = fixture['goals']['home']
                away_goals = fixture['goals']['away']
                fixture_id = fixture['fixture']['id']
                
                if status == 'FT':
                    query = text("UPDATE matches SET status = :status, home_goals = :home_goals, away_goals = :away_goals WHERE external_id = :external_id")
                    result = await session.execute(query, {'status': status, 'home_goals': home_goals, 'away_goals': away_goals, 'external_id': fixture_id})
                    
                    if result.rowcount > 0:
                        print(f"[OK] {home} {home_goals}-{away_goals} {away} (actualizado)")
                        updated += 1
                    else:
                        print(f"[SKIP] {home} vs {away} (no encontrado con ID {fixture_id})")
            
            await session.commit()
        
        print(f"\n{updated} partidos actualizados\n")
    
    await api.close()
    await db.close()

asyncio.run(test())
