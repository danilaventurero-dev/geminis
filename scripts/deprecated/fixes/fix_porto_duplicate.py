#!/usr/bin/env python3
"""Eliminar duplicados del partido de Porto."""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def fix_duplicates():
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
    print("ELIMINANDO DUPLICADOS DE PARTIDOS")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        # Buscar todos los duplicados (mismo home_team, fecha, liga pero diferente away_team)
        query = text("""
            SELECT 
                m1.id as id1,
                m1.home_team,
                m1.away_team as away1,
                m1.external_id as ext1,
                m2.id as id2,
                m2.away_team as away2,
                m2.external_id as ext2,
                m1.fecha,
                m1.league_name
            FROM matches m1
            JOIN matches m2 ON 
                m1.home_team = m2.home_team
                AND m1.fecha = m2.fecha
                AND m1.league_name = m2.league_name
                AND m1.id != m2.id
            WHERE m1.fecha::date = '2026-03-12'
            AND (
                (m1.away_team ILIKE '%porto%' AND m2.away_team ILIKE '%porto%')
                OR (m1.away_team ILIKE '%stuttgart%' AND m2.away_team ILIKE '%stuttgart%')
                OR (m1.away_team ILIKE '%villa%' AND m2.away_team ILIKE '%villa%')
            )
            ORDER BY m1.home_team, m1.fecha
        """)
        
        result = await session.execute(query)
        duplicates = result.fetchall()
        
        if not duplicates:
            print("✓ No se encontraron duplicados\n")
        else:
            print(f"Encontrados {len(duplicates)} pares de duplicados:\n")
            
            for dup in duplicates:
                print(f"{dup[1]} vs {dup[2]} / {dup[5]}")
                print(f"  ID1: {dup[0]} (ext: {dup[3]})")
                print(f"  ID2: {dup[4]} (ext: {dup[6]})")
                print(f"  Fecha: {dup[7]}")
                print(f"  Liga: {dup[8]}")
                
                # Determinar cuál eliminar (el que tiene external_id más largo/raro)
                if len(str(dup[3])) > len(str(dup[6])):
                    delete_id = dup[0]
                    keep_id = dup[4]
                    print(f"  ❌ Eliminar: {dup[0]} ({dup[2]})")
                    print(f"  ✓ Mantener: {dup[4]} ({dup[5]})")
                else:
                    delete_id = dup[4]
                    keep_id = dup[0]
                    print(f"  ❌ Eliminar: {dup[4]} ({dup[5]})")
                    print(f"  ✓ Mantener: {dup[0]} ({dup[2]})")
                
                # Verificar si hay picks asociados
                check_picks = text("""
                    SELECT COUNT(*) FROM value_picks WHERE match_id = :match_id
                """)
                result_picks = await session.execute(check_picks, {'match_id': str(delete_id)})
                picks_count = result_picks.scalar()
                
                if picks_count > 0:
                    print(f"  ⚠️  Tiene {picks_count} picks asociados, actualizando...")
                    
                    # Actualizar picks para que apunten al registro correcto
                    update_picks = text("""
                        UPDATE value_picks
                        SET match_id = :new_match_id
                        WHERE match_id = :old_match_id
                    """)
                    await session.execute(update_picks, {
                        'new_match_id': str(keep_id),
                        'old_match_id': str(delete_id)
                    })
                
                # Eliminar el duplicado
                delete_query = text("""
                    DELETE FROM matches WHERE id = :match_id
                """)
                await session.execute(delete_query, {'match_id': str(delete_id)})
                
                print(f"  ✓ Eliminado\n")
            
            await session.commit()
            print(f"✓ {len(duplicates)} duplicados eliminados\n")
    
    await db.close()

if __name__ == '__main__':
    asyncio.run(fix_duplicates())
