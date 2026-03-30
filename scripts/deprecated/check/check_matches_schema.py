#!/usr/bin/env python3
import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def check_schema():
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
                SELECT column_name, data_type 
                FROM information_schema.columns 
                WHERE table_name = 'matches'
                ORDER BY ordinal_position
            """)
            
            result = await session.execute(query)
            columns = result.fetchall()
            
            print("\nColumnas de la tabla 'matches':")
            for col in columns:
                print(f"  {col[0]:30} {col[1]}")
    
    finally:
        await db.close()

asyncio.run(check_schema())
