#!/usr/bin/env python3
"""Verificar fixture de Bundesliga."""

import asyncio
import os
from sqlalchemy import text
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()


async def check():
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
    await db.initialize()
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                m.id,
                m.home_team,
                m.away_team,
                m.league_name,
                m.fecha,
                m.round,
                m.created_at,
                mem.external_id as api_football_id
            FROM matches m
            LEFT JOIN match_external_mappings mem ON m.id = mem.internal_match_id
            WHERE m.home_team ILIKE '%gladbach%'
            AND m.away_team ILIKE '%pauli%'
            ORDER BY m.created_at DESC
            LIMIT 5
        """)
        
        result = await session.execute(query)
        rows = result.fetchall()
        
        print(f"\n{'='*100}")
        print("PARTIDOS GLADBACH vs ST. PAULI")
        print(f"{'='*100}\n")
        
        for row in rows:
            print(f"Match ID: {row.id}")
            print(f"  Home: {row.home_team}")
            print(f"  Away: {row.away_team}")
            print(f"  Liga: {row.league_name}")
            print(f"  Fecha: {row.fecha}")
            print(f"  Round: {row.round}")
            print(f"  Creado: {row.created_at}")
            print(f"  API-Football ID: {row.api_football_id}")
            print()
    
    await db.close()


if __name__ == "__main__":
    asyncio.run(check())
