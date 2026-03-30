#!/usr/bin/env python3
"""
Eliminar partidos duplicados y configurar sistema para prevenir futuros duplicados.

ESTRATEGIA:
1. API-Football es la ÚNICA fuente de verdad para crear partidos
2. Otras fuentes (The Odds API) solo agregan datos complementarios (odds)
3. Mapeo de IDs externos para relacionar datos sin duplicar
"""

import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
from datetime import datetime, timedelta
load_dotenv()

def normalize_name(name: str) -> str:
    """Normalizar nombre para comparación."""
    import unicodedata
    name = unicodedata.normalize('NFKD', name)
    name = name.encode('ASCII', 'ignore').decode('ASCII')
    return name.upper().strip()

async def fix():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    print(f"\n{'='*80}")
    print("ELIMINACIÓN DE DUPLICADOS Y PREVENCIÓN")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        # PASO 1: Identificar duplicados
        print("1. Identificando partidos duplicados...")
        
        query = text("""
            WITH normalized_matches AS (
                SELECT 
                    id,
                    UPPER(REGEXP_REPLACE(home_team, '[^A-Z0-9]', '', 'gi')) as home_norm,
                    UPPER(REGEXP_REPLACE(away_team, '[^A-Z0-9]', '', 'gi')) as away_norm,
                    DATE(fecha) as match_date,
                    external_id,
                    league_name,
                    status
                FROM matches
                WHERE status = 'NS'
            )
            SELECT 
                home_norm,
                away_norm,
                match_date,
                COUNT(*) as count,
                ARRAY_AGG(id) as match_ids,
                ARRAY_AGG(external_id) as external_ids
            FROM normalized_matches
            GROUP BY home_norm, away_norm, match_date
            HAVING COUNT(*) > 1
            ORDER BY match_date DESC
        """)
        
        result = await session.execute(query)
        duplicates = result.fetchall()
        
        print(f"   Encontrados {len(duplicates)} grupos de duplicados\n")
        
        if not duplicates:
            print("   [OK] No hay duplicados para eliminar\n")
        else:
            # PASO 2: Eliminar duplicados
            print("2. Eliminando duplicados...")
            
            total_deleted = 0
            
            for dup in duplicates:
                home_norm, away_norm, match_date, count, match_ids, external_ids = dup
                
                print(f"\n   Duplicado: {home_norm} vs {away_norm} ({match_date})")
                print(f"   IDs: {external_ids}")
                
                # Elegir el partido a mantener (el primero, asumiendo que es de API-Football)
                keep_id = match_ids[0]
                delete_ids = match_ids[1:]
                
                print(f"   Mantener: {keep_id} (ext_id={external_ids[0]})")
                print(f"   Eliminar: {delete_ids}")
                
                # Mover odds al partido principal
                for del_id in delete_ids:
                    query = text("""
                        UPDATE odds_data
                        SET match_id = :keep_id
                        WHERE match_id = :del_id
                    """)
                    await session.execute(query, {'keep_id': str(keep_id), 'del_id': str(del_id)})
                
                # Mover picks al partido principal
                for del_id in delete_ids:
                    query = text("""
                        UPDATE value_picks
                        SET match_id = :keep_id
                        WHERE match_id = :del_id
                    """)
                    await session.execute(query, {'keep_id': str(keep_id), 'del_id': str(del_id)})
                
                # Eliminar duplicados
                for del_id in delete_ids:
                    query = text("DELETE FROM matches WHERE id = :id")
                    await session.execute(query, {'id': str(del_id)})
                    total_deleted += 1
                
                await session.commit()
            
            print(f"\n   [OK] Eliminados {total_deleted} partidos duplicados\n")
        
        # PASO 3: Crear tablas de mapeo (sin foreign keys a teams por ahora)
        print("3. Creando tablas de mapeo...")
        
        # League mappings
        query = text("""
            CREATE TABLE IF NOT EXISTS league_external_mappings (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                internal_league_id UUID NOT NULL REFERENCES leagues(id) ON DELETE CASCADE,
                source VARCHAR(50) NOT NULL,
                external_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(source, external_id),
                UNIQUE(internal_league_id, source)
            )
        """)
        await session.execute(query)
        
        query = text("""
            CREATE INDEX IF NOT EXISTS idx_league_mappings_source_external 
            ON league_external_mappings(source, external_id)
        """)
        await session.execute(query)
        
        # Match mappings
        query = text("""
            CREATE TABLE IF NOT EXISTS match_external_mappings (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                internal_match_id UUID NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
                source VARCHAR(50) NOT NULL,
                external_id BIGINT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(source, external_id),
                UNIQUE(internal_match_id, source)
            )
        """)
        await session.execute(query)
        
        query = text("""
            CREATE INDEX IF NOT EXISTS idx_match_mappings_source_external 
            ON match_external_mappings(source, external_id)
        """)
        await session.execute(query)
        
        await session.commit()
        print("   [OK] Tablas creadas\n")
        
        # PASO 4: Migrar external_ids existentes
        print("4. Migrando external_ids a tablas de mapeo...")
        
        query = text("""
            INSERT INTO league_external_mappings (internal_league_id, source, external_id)
            SELECT id, 'api_football', external_id
            FROM leagues
            WHERE external_id IS NOT NULL
            ON CONFLICT (source, external_id) DO NOTHING
        """)
        result = await session.execute(query)
        league_count = result.rowcount
        
        query = text("""
            INSERT INTO match_external_mappings (internal_match_id, source, external_id)
            SELECT id, 'api_football', external_id
            FROM matches
            WHERE external_id IS NOT NULL
            ON CONFLICT (source, external_id) DO NOTHING
        """)
        result = await session.execute(query)
        match_count = result.rowcount
        
        await session.commit()
        
        print(f"   [OK] {league_count} ligas migradas")
        print(f"   [OK] {match_count} partidos migrados\n")
        
        # PASO 5: Verificar estado final
        print("5. Verificando estado final...")
        
        query = text("""
            SELECT COUNT(*) FROM matches WHERE status = 'NS'
        """)
        result = await session.execute(query)
        total_matches = result.scalar()
        
        query = text("""
            SELECT COUNT(*) FROM match_external_mappings
        """)
        result = await session.execute(query)
        total_mappings = result.scalar()
        
        print(f"   Partidos pendientes: {total_matches}")
        print(f"   Mapeos creados: {total_mappings}\n")
    
    await db.close()
    
    print(f"{'='*80}")
    print("CONFIGURACIÓN COMPLETADA")
    print(f"{'='*80}\n")
    print("REGLAS PARA PREVENIR DUPLICADOS:")
    print("1. API-Football es la ÚNICA fuente para crear partidos")
    print("2. Antes de crear partido, verificar si existe en match_external_mappings")
    print("3. Otras fuentes solo agregan datos complementarios (odds)")
    print("4. NUNCA crear partidos desde The Odds API u otras fuentes\n")

asyncio.run(fix())
