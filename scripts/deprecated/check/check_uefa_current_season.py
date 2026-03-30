#!/usr/bin/env python3
"""
Verificar datos de temporada actual para UEFA Europa League y Conference League.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check():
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
    print('DATOS TEMPORADA ACTUAL (2025-2026)')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                league_name,
                COUNT(*) as total,
                COUNT(CASE WHEN status = 'FT' THEN 1 END) as finished,
                COUNT(CASE WHEN status = 'NS' THEN 1 END) as upcoming,
                MIN(fecha) as first_match,
                MAX(fecha) as last_match
            FROM matches
            WHERE (league_name ILIKE '%europa league%' OR league_name ILIKE '%conference%')
            AND fecha >= '2025-07-01'
            GROUP BY league_name
            ORDER BY league_name
        """)
        
        result = await session.execute(query)
        leagues = result.fetchall()
        
        if leagues:
            for league in leagues:
                league_name = league[0]
                total = league[1]
                finished = league[2]
                upcoming = league[3]
                first = league[4].strftime('%Y-%m-%d') if league[4] else 'N/A'
                last = league[5].strftime('%Y-%m-%d') if league[5] else 'N/A'
                
                print(f"{league_name}:")
                print(f"  Total: {total} partidos")
                print(f"  Finalizados: {finished} | Próximos: {upcoming}")
                print(f"  Rango: {first} → {last}")
                
                # Verificar si cumple criterio de alta confianza (≥50 partidos)
                if finished >= 50:
                    print(f"  ✅ ALTA CONFIANZA (≥50 partidos finalizados)")
                elif finished >= 10:
                    print(f"  ⚠️  Confianza media (10-49 partidos)")
                else:
                    print(f"  ❌ Pocos datos (<10 partidos)")
                
                print()
        else:
            print("❌ No hay datos de temporada 2025-2026 para estas competiciones\n")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check())
