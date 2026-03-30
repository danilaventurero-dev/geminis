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
        port=int(os.getenv('DB_PORT')),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD')
    ))
    await db.initialize()
    async with db._get_session() as s:
        r = await s.execute(text("SELECT DISTINCT league_name FROM matches WHERE DATE(fecha) = CURRENT_DATE ORDER BY league_name"))
        print("\nLigas con partidos hoy:")
        for row in r.fetchall():
            print(f"  - {row[0]}")
    await db.close()

asyncio.run(check())
