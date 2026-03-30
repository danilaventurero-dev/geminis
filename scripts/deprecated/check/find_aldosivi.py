#!/usr/bin/env python3
"""
Buscar Aldosivi en DB.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def find():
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
        # Buscar variaciones
        query = text("""
            SELECT DISTINCT home_team, COUNT(*) as count
            FROM matches
            WHERE home_team ILIKE '%aldosivi%'
            AND status = 'FT'
            GROUP BY home_team
            
            UNION
            
            SELECT DISTINCT away_team, COUNT(*) as count
            FROM matches
            WHERE away_team ILIKE '%aldosivi%'
            AND status = 'FT'
            GROUP BY away_team
            
            ORDER BY count DESC
        """)
        
        result = await session.execute(query)
        teams = result.fetchall()
        
        if teams:
            print("\nEquipos encontrados con 'aldosivi':")
            for team in teams:
                print(f"  - '{team[0]}': {team[1]} partidos")
        else:
            print("\n❌ No se encontró ningún equipo con 'aldosivi'")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(find())
