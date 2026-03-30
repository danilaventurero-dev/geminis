#!/usr/bin/env python3
"""Verificar partidos de Liga Argentina, Brasileirão y Libertadores."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def check():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    ))
    
    await db.initialize()
    
    try:
        async with db._get_session() as session:
            # Partidos de hoy
            query = text("""
                SELECT 
                    home_team, 
                    away_team, 
                    league_name,
                    fecha,
                    id as match_id
                FROM matches 
                WHERE status = 'NS' 
                AND DATE(fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago') = CURRENT_DATE
                AND league_name IN ('Liga Argentina', 'Brasileirão', 'Copa Libertadores')
                ORDER BY league_name, fecha
            """)
            
            result = await session.execute(query)
            matches = result.fetchall()
            
            print(f"\n{'='*80}")
            print("PARTIDOS DE HOY - Liga Argentina, Brasileirão, Libertadores")
            print(f"{'='*80}\n")
            
            if not matches:
                print("❌ No hay partidos de estas ligas hoy\n")
                return
            
            for match in matches:
                print(f"{match[2]}:")
                print(f"   {match[0]} vs {match[1]}")
                print(f"   Fecha UTC: {match[3]}")
                print(f"   Match ID: {match[4]}")
                print()
            
            # Verificar si tienen odds
            print(f"{'='*80}")
            print("VERIFICANDO ODDS DISPONIBLES")
            print(f"{'='*80}\n")
            
            for match in matches:
                match_id = match[4]
                odds_query = text("""
                    SELECT COUNT(*) 
                    FROM odds 
                    WHERE match_id = :match_id
                """)
                result = await session.execute(odds_query, {'match_id': str(match_id)})
                odds_count = result.scalar()
                
                print(f"{match[0]} vs {match[1]}: {odds_count} odds")
    
    finally:
        await db.close()

if __name__ == '__main__':
    asyncio.run(check())
