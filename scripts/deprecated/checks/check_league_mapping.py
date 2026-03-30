#!/usr/bin/env python3
import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def check():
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
        # Verificar si existe la tabla
        r = await session.execute(text("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_name = 'league_mapping'
        """))
        exists = r.fetchone()
        print(f"Tabla league_mapping existe: {exists is not None}")
        
        if exists:
            r2 = await session.execute(text("SELECT COUNT(*) FROM league_mapping"))
            print(f"Registros en league_mapping: {r2.scalar()}")
            
            # Ver algunos registros
            r3 = await session.execute(text("SELECT * FROM league_mapping LIMIT 5"))
            print("\nPrimeros registros:")
            for row in r3.fetchall():
                print(f"  {row}")
    
    await db.close()

asyncio.run(check())
