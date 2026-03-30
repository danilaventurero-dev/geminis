#!/usr/bin/env python3
"""
Script para verificar el resultado del partido Liverpool.
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def check_result():
    """Verificar resultado del partido."""
    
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
                SELECT home_team, away_team, home_goals, away_goals, status
                FROM matches
                WHERE (home_team LIKE '%Galatasaray%' AND away_team LIKE '%Liverpool%')
                   OR (home_team LIKE '%Liverpool%' AND away_team LIKE '%Galatasaray%')
            """)
            
            result = await session.execute(query)
            match = result.fetchone()
            
            if match:
                print(f"\n{match[0]} {match[2]}-{match[3]} {match[1]}")
                print(f"Estado: {match[4]}\n")
            else:
                print("\nPartido no encontrado en la base de datos\n")
        
    except Exception as e:
        print(f"✗ Error: {e}")
        raise
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(check_result())
