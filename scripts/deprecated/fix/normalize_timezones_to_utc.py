#!/usr/bin/env python3
"""
Normalizar todas las fechas en la DB a UTC.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def normalize_to_utc():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=1,
        max_pool_size=5
    ))
    
    await db.initialize()
    
    print('\n' + '='*80)
    print('NORMALIZANDO FECHAS A UTC')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        
        # Verificar estado actual
        r = await session.execute(text("""
            SELECT 
                EXTRACT(TIMEZONE FROM fecha) as tz,
                COUNT(*) as count
            FROM matches
            GROUP BY EXTRACT(TIMEZONE FROM fecha)
            ORDER BY count DESC
        """))
        
        print("Estado actual:")
        for row in r.fetchall():
            tz = row[0]
            count = row[1]
            tz_name = "UTC" if tz == 0 else f"UTC{tz/3600:+.0f}"
            print(f"  {tz_name}: {count:,} partidos")
        
        print(f"\n{'='*80}")
        print("CONVIRTIENDO TODAS LAS FECHAS A UTC")
        print(f"{'='*80}\n")
        
        # Convertir todas las fechas a UTC
        query = text("""
            UPDATE matches
            SET fecha = fecha AT TIME ZONE 'UTC'
            WHERE EXTRACT(TIMEZONE FROM fecha) != 0
        """)
        
        result = await session.execute(query)
        updated = result.rowcount
        
        print(f"✓ {updated:,} partidos actualizados a UTC")
        
        await session.commit()
        
        # Verificar resultado
        r = await session.execute(text("""
            SELECT 
                EXTRACT(TIMEZONE FROM fecha) as tz,
                COUNT(*) as count
            FROM matches
            GROUP BY EXTRACT(TIMEZONE FROM fecha)
            ORDER BY count DESC
        """))
        
        print(f"\nEstado después de normalización:")
        for row in r.fetchall():
            tz = row[0]
            count = row[1]
            tz_name = "UTC" if tz == 0 else f"UTC{tz/3600:+.0f}"
            print(f"  {tz_name}: {count:,} partidos")
        
        # Verificar algunos ejemplos
        r = await session.execute(text("""
            SELECT 
                league_name,
                home_team,
                away_team,
                fecha AT TIME ZONE 'UTC' as fecha_utc,
                EXTRACT(TIMEZONE FROM fecha) as tz
            FROM matches
            ORDER BY fecha DESC
            LIMIT 5
        """))
        
        print(f"\nEjemplos de partidos (verificación):")
        for row in r.fetchall():
            league = row[0][:30]
            home = row[1][:20]
            away = row[2][:20]
            fecha = row[3]
            tz = row[4]
            tz_name = "UTC" if tz == 0 else f"UTC{tz/3600:+.0f}"
            print(f"  {fecha} ({tz_name}) - {home} vs {away} ({league})")
    
    await db.close()
    
    print(f"\n{'='*80}")
    print("✓ NORMALIZACIÓN COMPLETADA")
    print(f"{'='*80}\n")
    print("Todas las fechas ahora están en UTC.")
    print("El sistema puede convertir a zona horaria local cuando sea necesario.")
    print()

if __name__ == "__main__":
    asyncio.run(normalize_to_utc())
