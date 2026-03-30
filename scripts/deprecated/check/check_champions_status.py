#!/usr/bin/env python3
"""Verificar status de partidos de Champions."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check():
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
    
    async with db._get_session() as s:
        r = await s.execute(text("""
            SELECT home_team, away_team, status, home_goals, away_goals, fecha 
            FROM matches 
            WHERE league_name = 'UEFA Champions League' 
            AND fecha::date = '2026-03-10' 
            ORDER BY fecha
        """))
        rows = r.fetchall()
        
        print('\nPartidos de Champions en DB:')
        print('='*80)
        for row in rows:
            print(f'{row[0]} vs {row[1]}')
            print(f'  Status: {row[2]}')
            print(f'  Goles: {row[3]}-{row[4]}' if row[3] is not None else '  Goles: No disponibles')
            print(f'  Hora: {row[5]}')
            print()
    
    await db.close()

asyncio.run(check())
