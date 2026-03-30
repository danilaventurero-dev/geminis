#!/usr/bin/env python3
"""Verificar external_ids de las ligas en DB."""

import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
load_dotenv()

async def check():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    async with db._get_session() as session:
        query = text("""
            SELECT l.name, l.external_id, COUNT(m.id) as matches
            FROM leagues l
            LEFT JOIN matches m ON m.league_id = l.id
            WHERE m.status = 'NS'
            GROUP BY l.name, l.external_id
            ORDER BY l.name
        """)
        result = await session.execute(query, {})
        leagues = result.fetchall()
        
        print(f"\n{'='*80}")
        print("LIGAS CON PARTIDOS PENDIENTES")
        print(f"{'='*80}\n")
        
        for l in leagues:
            print(f"{l[0]}: external_id={l[1]} ({l[2]} partidos)")
    
    await db.close()

asyncio.run(check())
