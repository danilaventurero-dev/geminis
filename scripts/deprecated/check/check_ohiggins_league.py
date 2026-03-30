#!/usr/bin/env python3
"""
Verificar de qué liga son los partidos de O'Higgins.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=1,
        max_pool_size=5
    ))
    
    await db.initialize()
    
    async with db._get_session() as session:
        query = text("""
            SELECT league_name, COUNT(*) as count
            FROM matches
            WHERE (home_team ILIKE '%higgins%' OR away_team ILIKE '%higgins%')
            AND status = 'FT'
            GROUP BY league_name
            ORDER BY count DESC
        """)
        
        result = await session.execute(query)
        leagues = result.fetchall()
        
        print("\nLigas de O'Higgins:")
        for league in leagues:
            print(f"  - {league[0]}: {league[1]} partidos")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check())
