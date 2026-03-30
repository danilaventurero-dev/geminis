#!/usr/bin/env python3
"""Consolidar ligas duplicadas con mismo external_id."""

import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
load_dotenv()

async def consolidate():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    print(f"\n{'='*80}")
    print("CONSOLIDANDO LIGAS DUPLICADAS")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        # Encontrar ligas duplicadas por external_id
        query = text("""
            SELECT external_id, ARRAY_AGG(id ORDER BY (SELECT COUNT(*) FROM matches WHERE league_id = leagues.id) DESC) as league_ids
            FROM leagues
            WHERE external_id IS NOT NULL
            GROUP BY external_id
            HAVING COUNT(*) > 1
        """)
        result = await session.execute(query)
        duplicates = result.fetchall()
        
        print(f"Encontrados {len(duplicates)} grupos de ligas duplicadas\n")
        
        for dup in duplicates:
            external_id, league_ids = dup
            keep_id = league_ids[0]  # La que tiene más partidos
            delete_ids = league_ids[1:]
            
            print(f"external_id={external_id}:")
            print(f"  Mantener: {keep_id}")
            print(f"  Eliminar: {delete_ids}")
            
            # Mover partidos a la liga principal
            for del_id in delete_ids:
                query = text("""
                    UPDATE matches
                    SET league_id = :keep_id
                    WHERE league_id = :del_id
                """)
                await session.execute(query, {'keep_id': str(keep_id), 'del_id': str(del_id)})
            
            # Eliminar ligas duplicadas
            for del_id in delete_ids:
                query = text("DELETE FROM leagues WHERE id = :id")
                await session.execute(query, {'id': str(del_id)})
            
            await session.commit()
            print(f"  [OK] Consolidado\n")
        
        # Crear mapeos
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
    
    await db.close()

asyncio.run(consolidate())
