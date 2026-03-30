#!/usr/bin/env python3
"""
Ver estructura de la tabla matches.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_structure():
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
        # Ver columnas de matches
        query = text("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'matches'
            ORDER BY ordinal_position
        """)
        
        result = await session.execute(query)
        columns = result.fetchall()
        
        print("\nColumnas de la tabla 'matches':\n")
        for col in columns:
            print(f"  {col[0]}: {col[1]}")
        
        # Ver un ejemplo de registro
        query2 = text("SELECT * FROM matches LIMIT 1")
        result2 = await session.execute(query2)
        sample = result2.fetchone()
        
        if sample:
            print("\n\nEjemplo de registro:\n")
            for i, col in enumerate(columns):
                print(f"  {col[0]}: {sample[i]}")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_structure())
