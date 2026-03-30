#!/usr/bin/env python3
"""Poblar tabla de mapeos con datos existentes."""

import asyncio
import os
from sqlalchemy import text
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()


async def populate_mappings():
    """Poblar mapeos desde matches.external_id."""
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
    
    try:
        await db.initialize()
        
        async with db._get_session() as session:
            print("\n" + "="*80)
            print("POBLANDO TABLA DE MAPEOS")
            print("="*80 + "\n")
            
            # Poblar mapeos
            populate_sql = text("""
                INSERT INTO match_external_mappings (internal_match_id, source, external_id)
                SELECT 
                    id,
                    'api_football',
                    external_id
                FROM matches
                WHERE external_id IS NOT NULL
                ON CONFLICT (source, external_id) DO NOTHING;
            """)
            
            result = await session.execute(populate_sql)
            await session.commit()
            
            created_count = result.rowcount
            print(f"✅ {created_count} mapeos creados\n")
            
            # Verificar
            verify_sql = text("""
                SELECT COUNT(*) FROM match_external_mappings
            """)
            result = await session.execute(verify_sql)
            total_mappings = result.scalar()
            
            print(f"📊 Total de mapeos en la tabla: {total_mappings}\n")
            
            # Mostrar algunos ejemplos
            examples_sql = text("""
                SELECT 
                    m.home_team,
                    m.away_team,
                    m.league_name,
                    mem.external_id,
                    mem.source
                FROM match_external_mappings mem
                JOIN matches m ON mem.internal_match_id = m.id
                WHERE m.status = 'NS'
                ORDER BY m.fecha DESC
                LIMIT 5
            """)
            
            result = await session.execute(examples_sql)
            examples = result.fetchall()
            
            if examples:
                print("Ejemplos de mapeos creados:")
                for ex in examples:
                    print(f"  {ex[0]} vs {ex[1]} ({ex[2]})")
                    print(f"    Source: {ex[4]}, External ID: {ex[3]}\n")
            
            print("="*80)
            print("✅ COMPLETADO")
            print("="*80)
            
    finally:
        await db.close()


if __name__ == '__main__':
    asyncio.run(populate_mappings())
