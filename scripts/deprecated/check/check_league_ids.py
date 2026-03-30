#!/usr/bin/env python3
"""Verificar los league_id de las ligas sudamericanas."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_league_ids():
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
    
    print("="*80)
    print("LEAGUE IDs EN BASE DE DATOS")
    print("="*80)
    
    async with db._get_session() as session:
        # Obtener todos los league_id únicos con sus nombres
        query = text("""
            SELECT DISTINCT 
                league_id,
                league_name,
                COUNT(*) as match_count,
                MIN(fecha) as first_match,
                MAX(fecha) as last_match
            FROM matches
            WHERE league_name LIKE '%Libertadores%' 
               OR league_name LIKE '%Argentina%'
               OR league_name LIKE '%Brazil%'
               OR league_name LIKE '%Chile%'
            GROUP BY league_id, league_name
            ORDER BY league_name, match_count DESC
        """)
        result = await session.execute(query)
        
        print("\nLigas sudamericanas encontradas:")
        print("-" * 80)
        
        for row in result.fetchall():
            print(f"\nLiga: {row[1]}")
            print(f"  League ID: {row[0]}")
            print(f"  Partidos: {row[2]}")
            print(f"  Período: {row[3].date()} a {row[4].date()}")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_league_ids())
