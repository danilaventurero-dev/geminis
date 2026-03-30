#!/usr/bin/env python3
"""
Actualizar columnas normalizadas después de cambiar nombres de equipos.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def update_normalized_columns():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.name_normalizer import normalize_name
    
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
    print("ACTUALIZANDO COLUMNAS NORMALIZADAS")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        # Actualizar home_team_normalized y away_team_normalized para todos los partidos
        print("Actualizando home_team_normalized y away_team_normalized...")
        
        update_query = text("""
            UPDATE matches
            SET 
                home_team_normalized = UPPER(REGEXP_REPLACE(home_team, '[^a-zA-Z0-9]', '', 'g')),
                away_team_normalized = UPPER(REGEXP_REPLACE(away_team, '[^a-zA-Z0-9]', '', 'g'))
            WHERE home_team_normalized IS NULL 
               OR away_team_normalized IS NULL
               OR home_team_normalized != UPPER(REGEXP_REPLACE(home_team, '[^a-zA-Z0-9]', '', 'g'))
               OR away_team_normalized != UPPER(REGEXP_REPLACE(away_team, '[^a-zA-Z0-9]', '', 'g'))
        """)
        
        result = await session.execute(update_query)
        await session.commit()
        
        print(f"✓ {result.rowcount} registros actualizados\n")
        
        # Verificar algunos ejemplos
        verify_query = text("""
            SELECT home_team, home_team_normalized, COUNT(*) 
            FROM matches 
            WHERE home_team ILIKE '%torino%' OR home_team ILIKE '%parma%' OR home_team ILIKE '%pauli%'
            GROUP BY home_team, home_team_normalized
            ORDER BY home_team
        """)
        
        result = await session.execute(verify_query)
        rows = result.fetchall()
        
        print("Verificación de nombres normalizados:")
        for r in rows:
            print(f"  {r[0]} -> {r[1]} ({r[2]} partidos)")
        print()
    
    await db.close()
    
    print(f"{'='*80}")
    print("✅ ACTUALIZACIÓN COMPLETADA")
    print(f"{'='*80}\n")

if __name__ == "__main__":
    asyncio.run(update_normalized_columns())
