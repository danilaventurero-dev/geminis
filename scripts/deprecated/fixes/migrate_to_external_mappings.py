#!/usr/bin/env python3
"""
Migrar datos existentes al sistema de mapeo de IDs externos.

Este script:
1. Crea las tablas de mapeo si no existen
2. Migra external_id de leagues a league_external_mappings
3. Migra external_id de matches a match_external_mappings
4. Mantiene compatibilidad con código existente
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()


async def migrate():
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
    
    print(f"\n{'='*80}")
    print("MIGRACIÓN A SISTEMA DE MAPEO DE IDS EXTERNOS")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        # 1. Crear tablas de mapeo
        print("1. Creando tablas de mapeo...")
        
        with open('migrations/create_external_id_mappings.sql', 'r') as f:
            sql = f.read()
            
        # Ejecutar cada statement por separado
        for statement in sql.split(';'):
            statement = statement.strip()
            if statement:
                await session.execute(text(statement))
        
        await session.commit()
        print("   [OK] Tablas creadas\n")
        
        # 2. Migrar leagues
        print("2. Migrando external_ids de leagues...")
        
        query = text("""
            INSERT INTO league_external_mappings (internal_league_id, source, external_id)
            SELECT id, 'api_football', external_id
            FROM leagues
            WHERE external_id IS NOT NULL
            ON CONFLICT (source, external_id) DO NOTHING
        """)
        result = await session.execute(query)
        await session.commit()
        
        print(f"   [OK] {result.rowcount} ligas migradas\n")
        
        # 3. Migrar matches
        print("3. Migrando external_ids de matches...")
        
        query = text("""
            INSERT INTO match_external_mappings (internal_match_id, source, external_id)
            SELECT id, 'api_football', external_id
            FROM matches
            WHERE external_id IS NOT NULL
            ON CONFLICT (source, external_id) DO NOTHING
        """)
        result = await session.execute(query)
        await session.commit()
        
        print(f"   [OK] {result.rowcount} partidos migrados\n")
        
        # 4. Verificar migración
        print("4. Verificando migración...")
        
        # Contar mapeos de ligas
        query = text("SELECT COUNT(*) FROM league_external_mappings")
        result = await session.execute(query)
        league_count = result.scalar()
        
        # Contar mapeos de partidos
        query = text("SELECT COUNT(*) FROM match_external_mappings")
        result = await session.execute(query)
        match_count = result.scalar()
        
        print(f"   Mapeos de ligas: {league_count}")
        print(f"   Mapeos de partidos: {match_count}\n")
        
        # 5. Mostrar ejemplos
        print("5. Ejemplos de mapeos creados:")
        
        query = text("""
            SELECT l.name, lem.source, lem.external_id
            FROM league_external_mappings lem
            JOIN leagues l ON l.id = lem.internal_league_id
            LIMIT 5
        """)
        result = await session.execute(query)
        leagues = result.fetchall()
        
        print("\n   Ligas:")
        for league in leagues:
            print(f"   - {league[0]}: {league[1]} = {league[2]}")
        
        query = text("""
            SELECT m.home_team, m.away_team, mem.source, mem.external_id
            FROM match_external_mappings mem
            JOIN matches m ON m.id = mem.internal_match_id
            LIMIT 5
        """)
        result = await session.execute(query)
        matches = result.fetchall()
        
        print("\n   Partidos:")
        for match in matches:
            print(f"   - {match[0]} vs {match[1]}: {match[2]} = {match[3]}")
    
    await db.close()
    
    print(f"\n{'='*80}")
    print("MIGRACIÓN COMPLETADA")
    print(f"{'='*80}\n")
    print("NOTA: Las columnas external_id en leagues y matches se mantienen")
    print("      para compatibilidad con código existente.")
    print("      Gradualmente se migrará todo el código a usar las tablas de mapeo.\n")


if __name__ == "__main__":
    asyncio.run(migrate())
