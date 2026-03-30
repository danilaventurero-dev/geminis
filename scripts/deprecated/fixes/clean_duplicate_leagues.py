#!/usr/bin/env python3
"""Limpiar ligas duplicadas y crear mapeos."""

import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
load_dotenv()

async def clean():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    print(f"\n{'='*80}")
    print("LIMPIANDO LIGAS DUPLICADAS")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        # 1. Eliminar ligas vacías (sin partidos)
        query = text("""
            DELETE FROM leagues
            WHERE id NOT IN (
                SELECT DISTINCT league_id FROM matches
            )
        """)
        result = await session.execute(query)
        deleted = result.rowcount
        await session.commit()
        
        print(f"[OK] {deleted} ligas vacías eliminadas\n")
        
        # 2. Crear mapeos para ligas con partidos (solo una por external_id)
        query = text("""
            WITH ranked_leagues AS (
                SELECT l.id, l.external_id,
                       ROW_NUMBER() OVER (PARTITION BY l.external_id ORDER BY COUNT(m.id) DESC) as rn
                FROM leagues l
                JOIN matches m ON m.league_id = l.id
                WHERE l.external_id IS NOT NULL
                GROUP BY l.id, l.external_id
            )
            INSERT INTO league_external_mappings (internal_league_id, source, external_id)
            SELECT id, 'api_football', external_id
            FROM ranked_leagues
            WHERE rn = 1
            ON CONFLICT (source, external_id) DO NOTHING
        """)
        result = await session.execute(query)
        mapped = result.rowcount
        await session.commit()
        
        print(f"[OK] {mapped} mapeos creados\n")
        
        # 3. Verificar resultado
        query = text("""
            SELECT l.name, l.external_id, COUNT(m.id) as partidos,
                   CASE WHEN lem.external_id IS NOT NULL THEN 'SI' ELSE 'NO' END as tiene_mapeo
            FROM leagues l
            LEFT JOIN matches m ON m.league_id = l.id
            LEFT JOIN league_external_mappings lem ON lem.internal_league_id = l.id AND lem.source = 'api_football'
            GROUP BY l.name, l.external_id, lem.external_id
            HAVING COUNT(m.id) > 0
            ORDER BY l.name
        """)
        result = await session.execute(query)
        leagues = result.fetchall()
        
        print("Ligas activas:")
        for l in leagues:
            print(f"  {l[0]}: external_id={l[1]}, partidos={l[2]}, mapeo={l[3]}")
    
    await db.close()

asyncio.run(clean())
