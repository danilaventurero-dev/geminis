#!/usr/bin/env python3
"""Eliminar partidos duplicados manteniendo el que tiene odds."""

import asyncio
import os
from sqlalchemy import text
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()


async def fix_duplicates():
    """Eliminar duplicados manteniendo el partido con odds."""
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
            print("ELIMINANDO PARTIDOS DUPLICADOS")
            print("="*80 + "\n")
            
            # Encontrar duplicados
            find_duplicates_sql = text("""
                SELECT 
                    m1.id as id1,
                    m1.home_team as home1,
                    m1.away_team as away1,
                    m1.external_id as ext1,
                    m1.odds_over_25 as odds1,
                    m2.id as id2,
                    m2.home_team as home2,
                    m2.away_team as away2,
                    m2.external_id as ext2,
                    m2.odds_over_25 as odds2,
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
                ORDER BY m1.fecha DESC;
            """)
            
            result = await session.execute(find_duplicates_sql)
            duplicates = result.fetchall()
            
            if not duplicates:
                print("✅ No se encontraron duplicados")
                return
            
            print(f"Encontrados {len(duplicates)} pares de duplicados\n")
            
            deleted_count = 0
            for dup in duplicates:
                id1, home1, away1, ext1, odds1 = dup[0], dup[1], dup[2], dup[3], dup[4]
                id2, home2, away2, ext2, odds2 = dup[5], dup[6], dup[7], dup[8], dup[9]
                fecha = dup[10]
                
                print(f"📊 Duplicado encontrado:")
                print(f"   1) {home1} vs {away1} (ID: {ext1}, Odds: {odds1 or 'No'})")
                print(f"   2) {home2} vs {away2} (ID: {ext2}, Odds: {odds2 or 'No'})")
                print(f"   Fecha: {fecha}")
                
                # Decidir cuál eliminar
                # Prioridad: mantener el que tiene odds
                if odds1 and not odds2:
                    to_delete = id2
                    to_keep = id1
                    print(f"   ✅ Manteniendo partido 1 (tiene odds)")
                elif odds2 and not odds1:
                    to_delete = id1
                    to_keep = id2
                    print(f"   ✅ Manteniendo partido 2 (tiene odds)")
                else:
                    # Si ambos tienen odds o ninguno tiene, mantener el primero
                    to_delete = id2
                    to_keep = id1
                    print(f"   ✅ Manteniendo partido 1 (por defecto)")
                
                # Eliminar el duplicado
                delete_sql = text("DELETE FROM matches WHERE id = :match_id")
                await session.execute(delete_sql, {'match_id': to_delete})
                deleted_count += 1
                print(f"   ❌ Eliminado partido duplicado\n")
            
            await session.commit()
            
            print("="*80)
            print(f"✅ COMPLETADO: {deleted_count} partidos duplicados eliminados")
            print("="*80)
            
    finally:
        await db.close()


if __name__ == '__main__':
    asyncio.run(fix_duplicates())
