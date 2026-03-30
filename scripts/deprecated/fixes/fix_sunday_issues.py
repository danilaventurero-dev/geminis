"""
Corregir problemas detectados para el domingo.

Elimina partidos sin mapping que están duplicados.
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
    
    # Calcular domingo
    today_chile = get_chile_today()
    sunday_chile = today_chile + timedelta(days=2)
    start_utc, end_utc = get_chile_day_range_utc(sunday_chile)
    
    print("=" * 80)
    print(f"CORRECCIÓN DE PROBLEMAS - DOMINGO {sunday_chile}")
    print("=" * 80)
    
    async with db._get_session() as session:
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
            await db.close()
            return
        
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
    
    await db.close()
    
    print("\n" + "=" * 80)
    print("✅ CORRECCIÓN COMPLETADA")
    print("=" * 80)
    print("\nEjecutar nuevamente: py validate_sunday_mappings.py")

if __name__ == "__main__":
    asyncio.run(main())
