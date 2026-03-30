#!/usr/bin/env python3
"""Script para verificar mapeos de los partidos duplicados."""

import asyncio
import os
from sqlalchemy import text
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()


async def check_mappings():
    """Verificar mapeos de partidos."""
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
            # Verificar si existe la tabla de mappings
            check_table = text("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_name = 'external_id_mappings'
                )
            """)
            result = await session.execute(check_table)
            table_exists = result.scalar()
            
            if not table_exists:
                print("❌ La tabla 'external_id_mappings' NO EXISTE")
                print("   El sistema de mapeo no está implementado en la DB")
                return
            
            print("✅ La tabla 'external_id_mappings' existe\n")
            
            # Buscar mapeos para los partidos de La Liga
            query = text("""
                SELECT 
                    m.id,
                    m.home_team,
                    m.away_team,
                    m.external_id,
                    m.fecha,
                    COUNT(em.id) as mapping_count
                FROM matches m
                LEFT JOIN external_id_mappings em ON m.id = em.internal_id
                WHERE m.league_name = 'La Liga'
                AND DATE(m.fecha) = '2026-03-13'
                GROUP BY m.id, m.home_team, m.away_team, m.external_id, m.fecha
                ORDER BY m.home_team
            """)
            
            result = await session.execute(query)
            matches = result.fetchall()
            
            print(f"Partidos de La Liga hoy: {len(matches)}\n")
            
            for match in matches:
                match_id = match[0]
                home = match[1]
                away = match[2]
                external_id = match[3]
                fecha = match[4]
                mapping_count = match[5]
                
                print(f"📊 {home} vs {away}")
                print(f"   ID Interno: {match_id}")
                print(f"   External ID: {external_id}")
                print(f"   Fecha: {fecha}")
                print(f"   Mappings: {mapping_count}")
                
                if mapping_count > 0:
                    # Mostrar detalles de mappings
                    mapping_query = text("""
                        SELECT source, external_id, entity_type
                        FROM external_id_mappings
                        WHERE internal_id = :match_id
                    """)
                    mapping_result = await session.execute(mapping_query, {'match_id': match_id})
                    mappings = mapping_result.fetchall()
                    
                    for mapping in mappings:
                        print(f"      - {mapping[0]}: {mapping[1]} ({mapping[2]})")
                
                print()
    
    finally:
        await db.close()


if __name__ == '__main__':
    asyncio.run(check_mappings())
