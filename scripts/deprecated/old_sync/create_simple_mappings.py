#!/usr/bin/env python3
"""Crear tabla de mapeo simplificada solo para partidos."""

import asyncio
import os
from sqlalchemy import text
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()


async def create_mappings_table():
    """Crear tabla de mapeo simplificada."""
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
            print("CREANDO TABLA DE MAPEO DE IDS EXTERNOS")
            print("="*80 + "\n")
            
            # Crear tabla simplificada solo para partidos
            statements = [
                """
                CREATE TABLE IF NOT EXISTS match_external_mappings (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    internal_match_id UUID NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
                    source VARCHAR(50) NOT NULL,
                    external_id BIGINT NOT NULL,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(source, external_id),
                    UNIQUE(internal_match_id, source)
                )
                """,
                """
                CREATE INDEX IF NOT EXISTS idx_match_mappings_source_external 
                ON match_external_mappings(source, external_id)
                """,
                """
                CREATE INDEX IF NOT EXISTS idx_match_mappings_internal 
                ON match_external_mappings(internal_match_id)
                """
            ]
            
            for stmt in statements:
                await session.execute(text(stmt))
            
            await session.commit()
            
            print("✅ Tabla 'match_external_mappings' creada exitosamente\n")
            
            # Poblar con datos existentes de matches.external_id
            print("Poblando mapeos desde matches.external_id...")
            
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
            
            print(f"✅ {result.rowcount} mapeos creados desde datos existentes\n")
            
            # Verificar duplicados
            check_duplicates_sql = text("""
                SELECT 
                    m1.id as id1,
                    m1.home_team as home1,
                    m1.away_team as away1,
                    m1.external_id as ext1,
                    m2.id as id2,
                    m2.home_team as home2,
                    m2.away_team as away2,
                    m2.external_id as ext2,
                    m1.fecha
                FROM matches m1
                JOIN matches m2 ON 
                    m1.id < m2.id
                    AND m1.league_name = m2.league_name
                    AND DATE(m1.fecha) = DATE(m2.fecha)
                    AND (
                        LOWER(m1.home_team) SIMILAR TO LOWER(m2.home_team) || '%'
                        OR LOWER(m2.home_team) SIMILAR TO LOWER(m1.home_team) || '%'
                    )
                    AND (
                        LOWER(m1.away_team) SIMILAR TO LOWER(m2.away_team) || '%'
                        OR LOWER(m2.away_team) SIMILAR TO LOWER(m1.away_team) || '%'
                    )
                WHERE m1.status = 'NS' AND m2.status = 'NS'
                ORDER BY m1.fecha DESC
                LIMIT 10;
            """)
            
            result = await session.execute(check_duplicates_sql)
            duplicates = result.fetchall()
            
            if duplicates:
                print(f"⚠️  ENCONTRADOS {len(duplicates)} POSIBLES DUPLICADOS:\n")
                for dup in duplicates:
                    print(f"   Partido 1: {dup[1]} vs {dup[2]} (ID: {dup[0]}, Ext: {dup[3]})")
                    print(f"   Partido 2: {dup[5]} vs {dup[6]} (ID: {dup[4]}, Ext: {dup[7]})")
                    print(f"   Fecha: {dup[8]}")
                    print()
            else:
                print("✅ No se encontraron duplicados obvios\n")
            
            print("="*80)
            print("COMPLETADO")
            print("="*80)
            
    finally:
        await db.close()


if __name__ == '__main__':
    asyncio.run(create_mappings_table())
