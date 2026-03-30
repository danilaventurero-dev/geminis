"""
Investigar partidos sin mappings.

Verificar si estos partidos existen en match_external_mappings o si necesitan ser creados.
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
    
    tomorrow_chile = get_chile_today() + timedelta(days=1)
    start_utc, end_utc = get_chile_day_range_utc(tomorrow_chile)
    
    print("=" * 80)
    print(f"INVESTIGACIÓN DE PARTIDOS SIN MAPPING - {tomorrow_chile}")
    print("=" * 80)
    
    async with db._get_session() as session:
        # Obtener partidos de mañana sin mapping
        query = text("""
            SELECT 
                m.id,
                m.home_team,
                m.away_team,
                m.league_name,
                m.fecha,
                m.status
            FROM matches m
            LEFT JOIN match_external_mappings mem 
                ON m.id = mem.internal_match_id 
                AND mem.source = 'api_football'
            WHERE m.fecha >= :start_utc 
            AND m.fecha <= :end_utc
            AND mem.internal_match_id IS NULL
            ORDER BY m.league_name, m.fecha
        """)
        
        result = await session.execute(query, {"start_utc": start_utc, "end_utc": end_utc})
        matches_without_mapping = result.fetchall()
        
        if not matches_without_mapping:
            print("\n✅ Todos los partidos de mañana tienen mappings")
            await db.close()
            return
        
        print(f"\n❌ Encontrados {len(matches_without_mapping)} partidos sin mapping:\n")
        
        for match in matches_without_mapping:
            match_id, home, away, league, fecha, status = match
            print(f"Match ID: {match_id}")
            print(f"  {home} vs {away}")
            print(f"  Liga: {league}")
            print(f"  Fecha: {fecha}")
            print(f"  Status: {status}")
            
            # Verificar si hay algún mapping (de otra fuente)
            check_query = text("""
                SELECT source, external_id
                FROM match_external_mappings
                WHERE internal_match_id = :match_id
            """)
            
            result = await session.execute(check_query, {"match_id": match_id})
            other_mappings = result.fetchall()
            
            if other_mappings:
                print(f"  ⚠️  Tiene mappings de otras fuentes:")
                for source, ext_id in other_mappings:
                    print(f"     - {source}: {ext_id}")
            else:
                print(f"  ⚠️  NO tiene ningún mapping")
            
            print()
    
    await db.close()
    
    print("=" * 80)
    print("ANÁLISIS COMPLETADO")
    print("=" * 80)
    print("\nPosibles causas:")
    print("1. Partidos creados por The Odds API (no deberían existir)")
    print("2. Partidos creados manualmente sin mapping")
    print("3. Mappings eliminados accidentalmente")
    print("\nSolución:")
    print("- Si tienen mapping de 'the_odds_api', eliminar los partidos")
    print("- Si no tienen ningún mapping, sincronizar desde API-Football")

if __name__ == "__main__":
    asyncio.run(main())
