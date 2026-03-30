#!/usr/bin/env python3
import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def show_columns():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'), port=int(os.getenv('DB_PORT')),
        database=os.getenv('DB_NAME'), user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'), min_pool_size=1, max_pool_size=5
    ))
    
    await db.initialize()
    
    async with db._get_session() as session:
        # Ver columnas de la tabla matches
        result = await session.execute(text("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'matches'
            ORDER BY ordinal_position
        """))
        
        print("\nColumnas de la tabla 'matches':\n")
        for row in result:
            print(f"  {row[0]}: {row[1]}")
        print()
    
    await db.close()

asyncio.run(show_columns())
