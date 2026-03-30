#!/usr/bin/env python3
"""
Normalizar nombres de ligas argentinas en value_picks.
Todos los nombres deben ser "Liga Argentina".
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def normalize_names():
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
    
    print('\n' + '='*80)
    print('NORMALIZAR NOMBRES DE LIGAS ARGENTINAS')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        # Ver nombres actuales
        query = text("""
            SELECT DISTINCT competition
            FROM value_picks
            WHERE competition ILIKE '%argentina%'
            ORDER BY competition
        """)
        
        result = await session.execute(query)
        current_names = result.fetchall()
        
        print("Nombres actuales:")
        for name in current_names:
            print(f"  - {name[0]}")
        print()
        
        # Actualizar todos a "Liga Argentina"
        canonical_name = "Liga Argentina"
        
        update_query = text("""
            UPDATE value_picks
            SET competition = :canonical_name
            WHERE competition ILIKE '%argentina%'
            AND competition != :canonical_name
        """)
        
        result = await session.execute(update_query, {'canonical_name': canonical_name})
        rows_updated = result.rowcount
        
        await session.commit()
        
        print(f"✓ {rows_updated} picks actualizados a '{canonical_name}'")
        
        # Verificar
        result2 = await session.execute(query)
        new_names = result2.fetchall()
        
        print("\nNombres después de normalizar:")
        for name in new_names:
            print(f"  - {name[0]}")
        print()
        
        # También normalizar en tabla matches
        print(f"{'='*80}")
        print("NORMALIZAR EN TABLA MATCHES")
        print(f"{'='*80}\n")
        
        query_matches = text("""
            SELECT DISTINCT league_name
            FROM matches
            WHERE league_name ILIKE '%argentina%'
            ORDER BY league_name
        """)
        
        result3 = await session.execute(query_matches)
        match_names = result3.fetchall()
        
        print("Nombres actuales en matches:")
        for name in match_names:
            print(f"  - {name[0]}")
        print()
        
        update_matches = text("""
            UPDATE matches
            SET league_name = :canonical_name
            WHERE league_name ILIKE '%argentina%'
            AND league_name != :canonical_name
        """)
        
        result4 = await session.execute(update_matches, {'canonical_name': canonical_name})
        matches_updated = result4.rowcount
        
        await session.commit()
        
        print(f"✓ {matches_updated} partidos actualizados a '{canonical_name}'")
        
        # Verificar
        result5 = await session.execute(query_matches)
        new_match_names = result5.fetchall()
        
        print("\nNombres después de normalizar:")
        for name in new_match_names:
            print(f"  - {name[0]}")
        print()
    
    print(f"{'='*80}")
    print("✓ NORMALIZACIÓN COMPLETADA")
    print(f"{'='*80}\n")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(normalize_names())
