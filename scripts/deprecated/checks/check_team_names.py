#!/usr/bin/env python3
"""Verificar nombres de equipos en partidos de hoy."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def check():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    ))
    
    await db.initialize()
    
    try:
        async with db._get_session() as session:
            query = text("""
                SELECT 
                    m.home_team,
                    m.away_team,
                    m.league_name,
                    m.external_id as match_external_id,
                    l.external_id as league_external_id
                FROM matches m
                JOIN leagues l ON m.league_id = l.id
                WHERE m.status = 'NS' 
                AND DATE(m.fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago') = CURRENT_DATE
                AND m.league_name IN ('Liga Argentina', 'Brasileirão', 'Copa Libertadores')
                ORDER BY m.league_name, m.fecha
            """)
            
            result = await session.execute(query)
            matches = result.fetchall()
            
            print(f"\n{'='*80}")
            print("PARTIDOS Y EXTERNAL IDs")
            print(f"{'='*80}\n")
            
            for match in matches:
                print(f"{match[2]} (League ID: {match[4]}):")
                print(f"   {match[0]} vs {match[1]}")
                print(f"   Match External ID: {match[3]}")
                print()
    
    finally:
        await db.close()

if __name__ == '__main__':
    asyncio.run(check())
