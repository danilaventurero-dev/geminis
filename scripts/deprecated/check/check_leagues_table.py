#!/usr/bin/env python3
"""Verificar tabla leagues."""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def check_leagues():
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
            # Ver estructura de la tabla leagues
            query = text("""
                SELECT 
                    column_name, 
                    data_type, 
                    is_nullable
                FROM information_schema.columns
                WHERE table_name = 'leagues'
                ORDER BY ordinal_position
            """)
            
            result = await session.execute(query)
            columns = result.fetchall()
            
            print("\nESTRUCTURA DE LA TABLA 'leagues':")
            print("="*60)
            for col in columns:
                print(f"{col[0]:20} {col[1]:20} Nullable: {col[2]}")
            
            # Ver ligas existentes
            query2 = text("""
                SELECT id, name
                FROM leagues
                ORDER BY name
            """)
            
            result2 = await session.execute(query2)
            leagues = result2.fetchall()
            
            print("\n\nLIGAS EXISTENTES:")
            print("="*60)
            for league in leagues:
                print(f"{league[1]:40} {league[0]}")
    
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(check_leagues())
