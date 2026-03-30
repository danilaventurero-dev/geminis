#!/usr/bin/env python3
"""Verificar horarios de partidos en zona horaria de Chile."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
import pytz

load_dotenv()

async def check_times():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    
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
    
    chile_tz = pytz.timezone('America/Santiago')
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                home_team, 
                away_team, 
                league_name, 
                fecha as fecha_utc,
                fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago' as fecha_chile,
                (fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago')::date as date_chile
            FROM matches 
            WHERE fecha::date >= '2026-03-10' AND fecha::date <= '2026-03-11'
            AND (league_name LIKE '%Argentina%' OR league_name LIKE '%Brazil%')
            ORDER BY fecha
        """)
        result = await session.execute(query)
        
        print("Partidos de Argentina y Brasil:")
        print("="*80)
        for row in result.fetchall():
            print(f"\n{row[0]} vs {row[1]}")
            print(f"  Liga: {row[2]}")
            print(f"  UTC: {row[3]}")
            print(f"  Chile: {row[4]}")
            print(f"  Fecha Chile: {row[5]}")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_times())
