#!/usr/bin/env python3
import asyncio, os
from datetime import date
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
load_dotenv()

async def check():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    today = date.today()
    
    async with db._get_session() as session:
        print(f"\n{'='*80}")
        print(f"ODDS PARA PARTIDOS DE HOY ({today})")
        print(f"{'='*80}\n")
        
        query = text("""
            SELECT m.home_team, m.away_team, m.league_name, m.external_id,
                   COUNT(od.id) as odds_count
            FROM matches m
            LEFT JOIN odds_data od ON od.match_id = m.id::text
            WHERE m.fecha::date = :today
            GROUP BY m.home_team, m.away_team, m.league_name, m.external_id
            ORDER BY m.league_name, m.home_team
        """)
        result = await session.execute(query, {'today': today})
        matches = result.fetchall()
        
        for m in matches:
            status = "[OK]" if m[4] > 0 else "[NO ODDS]"
            print(f"{status} {m[0]} vs {m[1]}")
            print(f"     Liga: {m[2]} | ext_id={m[3]} | {m[4]} odds")
            print()
    
    await db.close()

asyncio.run(check())
