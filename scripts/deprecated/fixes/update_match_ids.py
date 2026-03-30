#!/usr/bin/env python3
"""
Actualizar external_ids de partidos existentes con los nuevos IDs correctos.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def update_match_ids():
    """Actualizar external_ids de partidos duplicados."""
    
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
        
        print(f"\n{'='*80}")
        print("ACTUALIZANDO EXTERNAL IDs DE PARTIDOS")
        print(f"{'='*80}\n")
        
        async with db._get_session() as session:
            # Encontrar partidos duplicados (mismo equipo, fecha, liga pero diferente external_id)
            query = text("""
                WITH duplicates AS (
                    SELECT 
                        m1.id as old_id,
                        m1.external_id as old_external_id,
                        m2.id as new_id,
                        m2.external_id as new_external_id,
                        m1.home_team,
                        m1.away_team,
                        m1.league_name,
                        m1.fecha
                    FROM matches m1
                    JOIN matches m2 ON 
                        m1.home_team = m2.home_team
                        AND m1.away_team = m2.away_team
                        AND m1.league_name = m2.league_name
                        AND DATE(m1.fecha) = DATE(m2.fecha)
                        AND m1.id != m2.id
                        AND m1.external_id < m2.external_id  -- El viejo tiene ID menor
                    WHERE m1.league_name IN ('Liga Argentina', 'Brasileirão')
                    AND DATE(m1.fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago') >= CURRENT_DATE
                )
                SELECT * FROM duplicates
                ORDER BY league_name, fecha
            """)
            
            result = await session.execute(query)
            duplicates = result.fetchall()
            
            if not duplicates:
                print("✓ No hay partidos duplicados para actualizar\n")
                return
            
            print(f"Encontrados {len(duplicates)} partidos duplicados:\n")
            
            updated = 0
            for dup in duplicates:
                old_id, old_ext_id, new_id, new_ext_id, home, away, league, fecha = dup
                
                print(f"{league}: {home} vs {away}")
                print(f"   Old ID: {old_ext_id} → New ID: {new_ext_id}")
                
                # Actualizar el external_id del partido viejo
                update_query = text("""
                    UPDATE matches
                    SET external_id = :new_external_id
                    WHERE id = :old_id
                """)
                
                await session.execute(update_query, {
                    'new_external_id': new_ext_id,
                    'old_id': old_id
                })
                
                # Eliminar el partido duplicado nuevo
                delete_query = text("""
                    DELETE FROM matches
                    WHERE id = :new_id
                """)
                
                await session.execute(delete_query, {'new_id': new_id})
                
                updated += 1
                print(f"   ✓ Actualizado y duplicado eliminado\n")
            
            await session.commit()
            
            print(f"{'='*80}")
            print(f"✅ {updated} partidos actualizados")
            print(f"{'='*80}\n")
            
            # Verificar partidos de hoy
            print(f"{'='*80}")
            print("VERIFICANDO PARTIDOS DE HOY")
            print(f"{'='*80}\n")
            
            verify_query = text("""
                SELECT 
                    league_name,
                    home_team,
                    away_team,
                    external_id
                FROM matches 
                WHERE status = 'NS' 
                AND DATE(fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago') = CURRENT_DATE
                AND league_name IN ('Liga Argentina', 'Brasileirão')
                ORDER BY league_name, fecha
            """)
            
            result = await session.execute(verify_query)
            matches = result.fetchall()
            
            if matches:
                print(f"Partidos de hoy con IDs actualizados:\n")
                for match in matches:
                    print(f"{match[0]}: {match[1]} vs {match[2]}")
                    print(f"   External ID: {match[3]}\n")
            else:
                print("⚠️  No hay partidos de hoy\n")
    
    finally:
        await db.close()

if __name__ == '__main__':
    asyncio.run(update_match_ids())
