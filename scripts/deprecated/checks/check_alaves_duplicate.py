import asyncio
import sys
import os
from dotenv import load_dotenv
sys.path.insert(0, '.')
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc

load_dotenv()

async def check_duplicate():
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
    
    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)
    
    query = text("""
        SELECT 
            m.match_id,
            m.home_team,
            m.away_team,
            m.competition,
            m.fecha,
            m.created_at,
            mem.external_id as api_football_id,
            mem.source
        FROM matches m
        LEFT JOIN match_external_mappings mem ON m.match_id = mem.internal_id
        WHERE m.fecha >= :start_utc 
        AND m.fecha <= :end_utc
        AND (m.home_team ILIKE '%alav%' OR m.away_team ILIKE '%villarreal%')
        ORDER BY m.home_team, m.created_at
    """)
    
    async with db.get_session() as session:
        result = await session.execute(query, {
            'start_utc': start_utc,
            'end_utc': end_utc
        })
        rows = result.fetchall()
        
        print(f"\n{'='*100}")
        print("PARTIDOS ALAVES vs VILLARREAL")
        print(f"{'='*100}\n")
        
        for row in rows:
            print(f"Match ID: {row.match_id}")
            print(f"  Home: {row.home_team}")
            print(f"  Away: {row.away_team}")
            print(f"  Liga: {row.competition}")
            print(f"  Fecha: {row.fecha}")
            print(f"  Creado: {row.created_at}")
            print(f"  API-Football ID: {row.api_football_id}")
            print(f"  Source: {row.source}")
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_duplicate())
