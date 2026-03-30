#!/usr/bin/env python3
"""Corregir horarios de partidos de hoy."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from datetime import datetime

load_dotenv()

async def fix_times():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    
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
    
    print("Corrigiendo horarios de partidos...")
    print("="*80)
    
    async with db._get_session() as session:
        # Corregir CA Tigre vs Velez: de 22:45 UTC a 01:00 UTC (22:00 Chile)
        query1 = text("""
            UPDATE matches
            SET fecha = '2026-03-11 01:00:00+00:00'
            WHERE home_team = 'CA Tigre BA' 
            AND away_team = 'Velez Sarsfield BA'
            AND fecha::date = '2026-03-10'
        """)
        await session.execute(query1)
        print("✓ CA Tigre vs Velez: 22:45 UTC → 01:00 UTC (22:00 Chile)")
        
        # Corregir Independiente vs Union: de 22:45 UTC a 01:00 UTC (22:00 Chile)
        query2 = text("""
            UPDATE matches
            SET fecha = '2026-03-11 01:00:00+00:00'
            WHERE home_team = 'Independiente' 
            AND away_team = 'Union Santa Fe'
            AND fecha::date = '2026-03-10'
        """)
        await session.execute(query2)
        print("✓ Independiente vs Union: 22:45 UTC → 01:00 UTC (22:00 Chile)")
        
        # Corregir Mirassol vs Santos: de 00:30 UTC a 01:00 UTC (22:00 Chile)
        query3 = text("""
            UPDATE matches
            SET fecha = '2026-03-11 01:00:00+00:00'
            WHERE home_team = 'Mirassol' 
            AND away_team = 'Santos'
            AND fecha::date = '2026-03-11'
        """)
        result3 = await session.execute(query3)
        if result3.rowcount > 0:
            print("✓ Mirassol vs Santos: 00:30 UTC → 01:00 UTC (22:00 Chile)")
        
        await session.commit()
        
        # Verificar
        print("\n" + "="*80)
        print("Verificando partidos corregidos:")
        print("="*80)
        
        query_check = text("""
            SELECT 
                home_team,
                away_team,
                fecha,
                fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago' as fecha_chile
            FROM matches
            WHERE (
                (home_team = 'CA Tigre BA' AND away_team = 'Velez Sarsfield BA')
                OR (home_team = 'Independiente' AND away_team = 'Union Santa Fe')
                OR (home_team = 'Newells Old Boys' AND away_team = 'Platense')
                OR (home_team = 'Sarmiento de Junin' AND away_team = 'Racing Club')
                OR (home_team = 'Mirassol' AND away_team = 'Santos')
            )
            AND fecha::date >= '2026-03-10'
            ORDER BY fecha
        """)
        result = await session.execute(query_check)
        
        print()
        for row in result.fetchall():
            print(f"{row[0]} vs {row[1]}")
            print(f"  UTC: {row[2]}")
            print(f"  Chile: {row[3]}")
            print()
    
    await db.close()
    print("✓ Horarios corregidos exitosamente")

if __name__ == "__main__":
    asyncio.run(fix_times())
