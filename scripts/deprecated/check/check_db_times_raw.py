#!/usr/bin/env python3
"""Ver los horarios exactos guardados en la DB."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check():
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
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                home_team,
                away_team,
                fecha,
                league_name
            FROM matches
            WHERE league_name LIKE '%Argentina%'
            AND home_team IN ('Newells Old Boys', 'Sarmiento de Junin', 'CA Tigre BA')
            ORDER BY fecha
        """)
        result = await session.execute(query)
        
        print("Partidos de Argentina en la DB:")
        print("="*80)
        for row in result.fetchall():
            print(f"\n{row[0]} vs {row[1]}")
            print(f"  Liga: {row[3]}")
            print(f"  Fecha (como está en DB): {row[2]}")
            print(f"  Timezone de la fecha: {row[2].tzinfo}")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check())
