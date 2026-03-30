#!/usr/bin/env python3
"""Revertir todo a trabajar en UTC."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def revert():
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
    
    print("Revirtiendo a UTC...")
    print("="*80)
    
    async with db._get_session() as session:
        # Revertir CA Tigre vs Velez: de 01:00 UTC a 22:45 UTC
        query1 = text("""
            UPDATE matches
            SET fecha = '2026-03-10 22:45:00+00:00'
            WHERE home_team = 'CA Tigre BA' 
            AND away_team = 'Velez Sarsfield BA'
            AND fecha::date >= '2026-03-10'
        """)
        await session.execute(query1)
        print("✓ CA Tigre vs Velez: 01:00 UTC → 22:45 UTC")
        
        # Revertir Independiente vs Union: de 01:00 UTC a 22:45 UTC
        query2 = text("""
            UPDATE matches
            SET fecha = '2026-03-10 22:45:00+00:00'
            WHERE home_team = 'Independiente' 
            AND away_team = 'Union Santa Fe'
            AND fecha::date >= '2026-03-10'
        """)
        await session.execute(query2)
        print("✓ Independiente vs Union: 01:00 UTC → 22:45 UTC")
        
        await session.commit()
        
        # Verificar todos los partidos de hoy en UTC
        print("\n" + "="*80)
        print("Partidos de hoy (UTC):")
        print("="*80)
        
        query_check = text("""
            SELECT 
                home_team,
                away_team,
                league_name,
                fecha
            FROM matches
            WHERE fecha::date = '2026-03-10'
            ORDER BY fecha
        """)
        result = await session.execute(query_check)
        
        print()
        for row in result.fetchall():
            print(f"{row[2]}: {row[0]} vs {row[1]} - {row[3]}")
    
    await db.close()
    print("\n✓ Revertido a UTC")

if __name__ == "__main__":
    asyncio.run(revert())
