#!/usr/bin/env python3
"""Verificar estadísticas de competiciones UEFA."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def main():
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
    
    try:
        async with db._get_session() as session:
            query = text("""
                SELECT 
                    league_name,
                    COUNT(*) as total,
                    SUM(CASE WHEN status='FT' THEN 1 ELSE 0 END) as finalizados,
                    SUM(CASE WHEN status='NS' THEN 1 ELSE 0 END) as futuros
                FROM matches
                WHERE league_name IN ('UEFA Europa League', 'UEFA Europa Conference League')
                AND fecha >= '2025-07-01'
                GROUP BY league_name
                ORDER BY league_name
            """)
            
            result = await session.execute(query)
            rows = result.fetchall()
            
            print("\n" + "="*80)
            print("ESTADÍSTICAS COMPETICIONES UEFA - TEMPORADA 2025-2026")
            print("="*80 + "\n")
            
            for row in rows:
                league = row[0]
                total = row[1]
                finalizados = row[2]
                futuros = row[3]
                
                print(f"{league}:")
                print(f"  Total partidos: {total}")
                print(f"  Finalizados: {finalizados}")
                print(f"  Futuros: {futuros}")
                
                if finalizados >= 50:
                    print(f"  ✅ ALTA CONFIANZA (≥50 partidos finalizados)")
                else:
                    print(f"  ⚠️  Confianza baja ({50 - finalizados} partidos más para alta confianza)")
                print()
    
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(main())
