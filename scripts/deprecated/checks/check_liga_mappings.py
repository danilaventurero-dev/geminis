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
        # Ligas Argentina
        r = await session.execute(text("SELECT id, name, season FROM leagues WHERE name LIKE '%Argentina%'"))
        print('Ligas Argentina en DB:')
        for row in r.fetchall():
            print(f'  {row[1]} - Season {row[2]} - ID: {row[0]}')
        
        # Mapeos
        r2 = await session.execute(text("""
            SELECT internal_league_id, source, external_id 
            FROM league_external_mappings 
            WHERE internal_league_id IN (SELECT id FROM leagues WHERE name LIKE '%Argentina%')
        """))
        print('\nMapeos de ligas Argentina:')
        rows = r2.fetchall()
        if rows:
            for row in rows:
                print(f'  League ID: {row[0]}, Source: {row[1]}, External: {row[2]}')
        else:
            print('  [!] NO HAY MAPEOS')
        
        # Verificar de dónde vienen los partidos
        r3 = await session.execute(text("""
            SELECT DISTINCT m.league_name, l.id, l.season, COUNT(*) as num_matches
            FROM matches m
            JOIN leagues l ON m.league_name = l.name
            WHERE m.league_name LIKE '%Argentina%'
            GROUP BY m.league_name, l.id, l.season
        """))
        print('\nPartidos por liga Argentina:')
        for row in r3.fetchall():
            print(f'  {row[0]} (Season {row[2]}): {row[3]} partidos')
    
    await db.close()

asyncio.run(check())
