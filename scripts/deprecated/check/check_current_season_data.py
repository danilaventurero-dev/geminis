#!/usr/bin/env python3
"""
Verificar qué ligas tienen datos de la temporada 2025-2026.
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
    print('LIGAS CON DATOS TEMPORADA 2025-2026')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        # Partidos de temporada actual (2025-2026)
        query = text("""
            SELECT 
                league_name,
                COUNT(*) as total_matches,
                COUNT(CASE WHEN status = 'FT' THEN 1 END) as finished_matches,
                COUNT(CASE WHEN status = 'NS' THEN 1 END) as upcoming_matches,
                MIN(fecha) as first_match,
                MAX(fecha) as last_match
            FROM matches
            WHERE fecha >= '2025-07-01'
            GROUP BY league_name
            ORDER BY finished_matches DESC, league_name
        """)
        
        result = await session.execute(query)
        leagues = result.fetchall()
        
        print(f"Total de ligas: {len(leagues)}\n")
        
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
            
            # Verificar si tiene suficientes datos para xG (mínimo 10 partidos finalizados)
            if finished >= 10:
                print(f"  ✓ Suficientes datos para xG")
            elif finished > 0:
                print(f"  ⚠️  Pocos datos ({finished} partidos)")
            else:
                print(f"  ❌ Sin datos históricos")
            
            print()
        
        # Resumen
        print('='*80)
        print('RESUMEN')
        print('='*80 + '\n')
        
        with_data = sum(1 for l in leagues if l[2] >= 10)
        some_data = sum(1 for l in leagues if 0 < l[2] < 10)
        no_data = sum(1 for l in leagues if l[2] == 0)
        
        print(f"✓ Ligas con suficientes datos (≥10 partidos): {with_data}")
        print(f"⚠️  Ligas con pocos datos (1-9 partidos): {some_data}")
        print(f"❌ Ligas sin datos históricos: {no_data}")
        print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check())
