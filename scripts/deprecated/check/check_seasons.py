#!/usr/bin/env python3
import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def check_seasons():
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
    
    try:
        await db.initialize()
        
        async with db._get_session() as session:
            query = text("""
                SELECT 
                    league_name,
                    EXTRACT(YEAR FROM MIN(fecha)) as first_year,
                    EXTRACT(YEAR FROM MAX(fecha)) as last_year,
                    COUNT(*) as total_matches,
                    COUNT(CASE WHEN status = 'FT' THEN 1 END) as finished_matches
                FROM matches
                GROUP BY league_name
                ORDER BY league_name
            """)
            
            result = await session.execute(query)
            rows = result.fetchall()
            
            print("\nTemporadas disponibles por liga:")
            print(f"{'='*80}")
            for row in rows:
                print(f"{row[0]}:")
                print(f"  Período: {int(row[1])} - {int(row[2])}")
                print(f"  Total partidos: {row[3]} ({row[4]} finalizados)")
    
    finally:
        await db.close()

asyncio.run(check_seasons())
