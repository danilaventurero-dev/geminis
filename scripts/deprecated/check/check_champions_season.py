#!/usr/bin/env python3
"""
Verificar datos de Champions League temporada actual.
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
    print('CHAMPIONS LEAGUE - TEMPORADA 2025-2026')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                COUNT(*) as total,
                COUNT(CASE WHEN status = 'FT' THEN 1 END) as finished,
                COUNT(CASE WHEN status = 'NS' THEN 1 END) as upcoming,
                MIN(fecha) as first_match,
                MAX(fecha) as last_match
            FROM matches
            WHERE league_name ILIKE '%champions%'
            AND fecha >= '2025-07-01'
        """)
        
        result = await session.execute(query)
        stats = result.fetchone()
        
        total = stats[0]
        finished = stats[1]
        upcoming = stats[2]
        first = stats[3].strftime('%Y-%m-%d') if stats[3] else 'N/A'
        last = stats[4].strftime('%Y-%m-%d') if stats[4] else 'N/A'
        
        print(f"Total partidos: {total}")
        print(f"Finalizados: {finished}")
        print(f"Próximos: {upcoming}")
        print(f"Rango: {first} → {last}\n")
        
        if finished >= 50:
            print(f"✅ ALTA CONFIANZA (≥50 partidos finalizados)")
        elif finished >= 10:
            print(f"⚠️  Confianza media (10-49 partidos)")
        else:
            print(f"❌ Pocos datos (<10 partidos)")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check())
