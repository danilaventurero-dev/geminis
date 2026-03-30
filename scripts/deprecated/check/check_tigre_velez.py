#!/usr/bin/env python3
"""Verificar nombres de Tigre y Velez en la DB."""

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
            SELECT DISTINCT home_team 
            FROM matches 
            WHERE league_name LIKE '%Argentina%' 
            AND (home_team LIKE '%Tigre%' OR home_team LIKE '%Velez%')
            ORDER BY home_team
        """)
        result = await session.execute(query)
        
        print('Equipos con Tigre o Velez en Liga Argentina:')
        for row in result.fetchall():
            print(f'  - {row[0]}')
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check())
