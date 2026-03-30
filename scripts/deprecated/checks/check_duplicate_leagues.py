#!/usr/bin/env python3
"""Verificar ligas duplicadas."""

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
        # Buscar ligas con mismo nombre
        query = text("""
            SELECT name, external_id, id
            FROM leagues
            WHERE name IN ('La Liga', 'Liga Argentina')
            ORDER BY name, external_id
        """)
        result = await session.execute(query)
        leagues = result.fetchall()
        
        print(f"\n{'='*80}")
        print("LIGAS DUPLICADAS")
        print(f"{'='*80}\n")
        
        for l in leagues:
            # Ver si tiene mapeo
            query = text("""
                SELECT source, external_id
                FROM league_external_mappings
                WHERE internal_league_id = :league_id
            """)
            result = await session.execute(query, {'league_id': str(l[2])})
            mappings = result.fetchall()
            
            # Ver cuántos partidos tiene
            query = text("""
                SELECT COUNT(*) FROM matches WHERE league_id = :league_id
            """)
            result = await session.execute(query, {'league_id': str(l[2])})
            match_count = result.scalar()
            
            print(f"{l[0]}: id={l[2]}, external_id={l[1]}")
            print(f"  Partidos: {match_count}")
            print(f"  Mapeos: {mappings if mappings else 'NINGUNO'}")
            print()
    
    await db.close()

asyncio.run(check())
