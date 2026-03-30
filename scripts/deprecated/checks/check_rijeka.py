#!/usr/bin/env python3
import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from sqlalchemy import text
load_dotenv()

async def check():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    api_config = APIConfig(api_url=os.getenv('API_URL','https://v3.football.api-sports.io'),api_key=os.getenv('API_KEY',''),connection_timeout=5,read_timeout=30,rate_limit_per_minute=100)
    db = DatabaseManager(db_config)
    api = APIClient(api_config)
    await db.initialize()

    # DB
    async with db._get_session() as session:
        result = await session.execute(text("""
            SELECT id, home_team, away_team, external_id, status, league_name, fecha
            FROM matches
            WHERE (home_team ILIKE '%rijeka%' OR away_team ILIKE '%rijeka%')
            ORDER BY fecha DESC LIMIT 5
        """))
        rows = result.fetchall()
        print("\n=== RIJEKA EN DB ===")
        for r in rows:
            print(f"  id={r[0]}, home='{r[1]}', away='{r[2]}', ext_id={r[3]}, status={r[4]}, liga={r[5]}, fecha={r[6]}")

    # API - Conference League ayer
    print("\n=== CONFERENCE LEAGUE EN API (2026-03-12) ===")
    response = await api.get_fixtures(league_id=848, season=2025, from_date='2026-03-12', to_date='2026-03-12')
    if response.success and response.data:
        fixtures = response.data.get('response', [])
        print(f"Total fixtures: {len(fixtures)}")
        for f in fixtures:
            home = f['teams']['home']['name']
            away = f['teams']['away']['name']
            fid = f['fixture']['id']
            status = f['fixture']['status']['short']
            hg = f['goals']['home']
            ag = f['goals']['away']
            if 'Rijeka' in home or 'Rijeka' in away or 'Strasbourg' in home or 'Strasbourg' in away:
                print(f"  [MATCH] {home} vs {away} | ID={fid} | {status} | {hg}-{ag}")
            else:
                print(f"  {home} vs {away} | ID={fid} | {status}")

    await api.close()
    await db.close()

asyncio.run(check())
