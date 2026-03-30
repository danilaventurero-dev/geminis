"""
Corregir todos los problemas de mappings detectados.

1. Eliminar partidos sin mapping (creados incorrectamente)
2. Sincronizar resultados de partidos FT con NULL goals
"""

import asyncio
import os
from datetime import timedelta
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc

load_dotenv()

async def delete_matches_without_mapping(session):
    """Eliminar partidos que no tienen mapping a API-Football."""
    print("\n" + "=" * 80)
    print("PASO 1: ELIMINAR PARTIDOS SIN MAPPING")
    print("=" * 80)
    
    tomorrow_chile = get_chile_today() + timedelta(days=1)
    start_utc, end_utc = get_chile_day_range_utc(tomorrow_chile)
    
    # Encontrar partidos sin mapping
    query = text("""
        SELECT 
            m.id,
            m.home_team,
            m.away_team,
            m.league_name
        FROM matches m
        LEFT JOIN match_external_mappings mem 
            ON m.id = mem.internal_match_id 
            AND mem.source = 'api_football'
        WHERE m.fecha >= :start_utc 
        AND m.fecha <= :end_utc
        AND mem.internal_match_id IS NULL
    """)
    
    result = await session.execute(query, {"start_utc": start_utc, "end_utc": end_utc})
    matches_to_delete = result.fetchall()
    
    if not matches_to_delete:
        print("\n✅ No hay partidos sin mapping para eliminar")
        return 0
    
    print(f"\n❌ Encontrados {len(matches_to_delete)} partidos sin mapping:")
    for match in matches_to_delete:
        match_id, home, away, league = match
        print(f"  - {home} vs {away} ({league})")
    
    # Eliminar partidos
    delete_query = text("""
        DELETE FROM matches
        WHERE id IN (
            SELECT m.id
            FROM matches m
            LEFT JOIN match_external_mappings mem 
                ON m.id = mem.internal_match_id 
                AND mem.source = 'api_football'
            WHERE m.fecha >= :start_utc 
            AND m.fecha <= :end_utc
            AND mem.internal_match_id IS NULL
        )
    """)
    
    result = await session.execute(delete_query, {"start_utc": start_utc, "end_utc": end_utc})
    deleted_count = result.rowcount
    await session.commit()
    
    print(f"\n✅ Eliminados {deleted_count} partidos sin mapping")
    return deleted_count


async def fix_null_goals_status(session):
    """Cambiar status de partidos con NULL goals de FT a NS."""
    print("\n" + "=" * 80)
    print("PASO 2: CORREGIR STATUS DE PARTIDOS CON NULL GOALS")
    print("=" * 80)
    
    # Encontrar partidos FT con NULL goals
    query = text("""
        SELECT 
            id,
            home_team,
            away_team,
            league_name,
            fecha
        FROM matches
        WHERE status = 'FT'
        AND (home_goals IS NULL OR away_goals IS NULL)
        AND fecha >= NOW() - INTERVAL '30 days'
    """)
    
    result = await session.execute(query)
    matches_with_null = result.fetchall()
    
    if not matches_with_null:
        print("\n✅ No hay partidos FT con NULL goals")
        return 0
    
    print(f"\n❌ Encontrados {len(matches_with_null)} partidos FT con NULL goals")
    print("Cambiando status de 'FT' a 'NS' para permitir re-sincronización...")
    
    # Cambiar status a NS
    update_query = text("""
        UPDATE matches
        SET status = 'NS', updated_at = CURRENT_TIMESTAMP
        WHERE status = 'FT'
        AND (home_goals IS NULL OR away_goals IS NULL)
        AND fecha >= NOW() - INTERVAL '30 days'
    """)
    
    result = await session.execute(update_query)
    updated_count = result.rowcount
    await session.commit()
    
    print(f"\n✅ Actualizados {updated_count} partidos de 'FT' a 'NS'")
    print("   Ahora pueden ser re-sincronizados con: py cli.py sync --update-results")
    return updated_count


async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=2,
        max_pool_size=5
    ))
    await db.initialize()
    
    print("=" * 80)
    print("CORRECCIÓN DE PROBLEMAS DE MAPPINGS")
    print("=" * 80)
    
    async with db._get_session() as session:
        # Paso 1: Eliminar partidos sin mapping
        deleted = await delete_matches_without_mapping(session)
        
        # Paso 2: Corregir status de partidos con NULL goals
        updated = await fix_null_goals_status(session)
    
    await db.close()
    
    print("\n" + "=" * 80)
    print("RESUMEN")
    print("=" * 80)
    print(f"Partidos eliminados (sin mapping): {deleted}")
    print(f"Partidos actualizados (FT → NS): {updated}")
    print("\n✅ CORRECCIÓN COMPLETADA")
    print("\nPróximos pasos:")
    print("1. Ejecutar: py cli.py sync --update-results")
    print("2. Ejecutar: py validate_tomorrow_mappings.py")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(main())
