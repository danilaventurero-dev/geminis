#!/usr/bin/env python3
"""Crear mapeos faltantes de ligas."""

import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
load_dotenv()

async def fix():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    print(f"\n{'='*80}")
    print("CREANDO MAPEOS FALTANTES DE LIGAS")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        # Insertar mapeos desde external_id de leagues
        query = text("""
            INSERT INTO league_external_mappings (internal_league_id, source, external_id)
            SELECT id, 'api_football', external_id
            FROM leagues
            WHERE external_id IS NOT NULL
            ON CONFLICT (source, external_id) DO NOTHING
        """)
        result = await session.execute(query)
        await session.commit()
        
        print(f"[OK] {result.rowcount} mapeos creados\n")
        
        # Verificar ligas con partidos de hoy
        query = text("""
            SELECT DISTINCT l.name, l.external_id, 
                   CASE WHEN lem.external_id IS NOT NULL THEN 'SI' ELSE 'NO' END as tiene_mapeo
            FROM leagues l
            JOIN matches m ON m.league_id = l.id
            LEFT JOIN league_external_mappings lem ON lem.internal_league_id = l.id AND lem.source = 'api_football'
            WHERE m.status = 'NS'
            AND DATE(m.fecha) = CURRENT_DATE
            ORDER BY l.name
        """)
        result = await session.execute(query)
        leagues = result.fetchall()
        
        print("Ligas con partidos hoy:")
        for l in leagues:
            print(f"  {l[0]}: external_id={l[1]}, mapeo={l[2]}")
    
    await db.close()

asyncio.run(fix())
