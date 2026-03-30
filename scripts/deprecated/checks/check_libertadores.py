#!/usr/bin/env python3
import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def check():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT')),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=1,
        max_pool_size=5
    ))
    await db.initialize()
    
    async with db._get_session() as s:
        # Buscar Libertadores
        r = await s.execute(text("""
            SELECT 
                league_name,
                COUNT(*) as total,
                COUNT(CASE WHEN status = 'FT' THEN 1 END) as finished,
                COUNT(CASE WHEN status = 'FT' AND fecha >= '2025-07-01' THEN 1 END) as current_season,
                COUNT(CASE WHEN status = 'NS' AND DATE(fecha) = CURRENT_DATE THEN 1 END) as today
            FROM matches 
            WHERE league_name LIKE '%Libertadores%' OR league_name LIKE '%Sudamericana%'
            GROUP BY league_name
        """))
        
        print("\nCOPA LIBERTADORES Y SUDAMERICANA:\n")
        for row in r.fetchall():
            print(f"{row[0]}:")
            print(f"  Total: {row[1]} partidos")
            print(f"  Finalizados: {row[2]}")
            print(f"  Temporada actual: {row[3]}")
            print(f"  Hoy: {row[4]}")
            print()
    
    await db.close()

asyncio.run(check())
