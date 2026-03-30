#!/usr/bin/env python3
"""
Verificar partidos de Botafogo vs Barcelona SC.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_botafogo():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import format_chile_datetime
    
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
    print('PARTIDOS: Botafogo vs Barcelona SC')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        result = await session.execute(text("""
            SELECT 
                id,
                league_name,
                home_team,
                away_team,
                fecha,
                status,
                created_at
            FROM matches
            WHERE home_team ILIKE '%botafogo%'
            AND away_team ILIKE '%barcelona%'
            ORDER BY fecha
        """))
        
        matches = result.fetchall()
        
        print(f"Encontrados {len(matches)} partidos:\n")
        
        for i, m in enumerate(matches, 1):
            match_id = m[0]
            league = m[1]
            fecha_utc = m[4]
            fecha_chile = format_chile_datetime(fecha_utc)
            
            print(f"{i}. {league}")
            print(f"   {m[2]} vs {m[3]}")
            print(f"   Match ID: {match_id}")
            print(f"   Fecha Chile: {fecha_chile}")
            print(f"   Fecha UTC: {fecha_utc}")
            print(f"   Status: {m[5]}")
            print(f"   Creado: {m[6]}")
            
            # Verificar cuotas
            odds_result = await session.execute(text("""
                SELECT goal_line, over_odds, under_odds
                FROM odds_data
                WHERE match_id = :match_id
            """), {'match_id': str(match_id)})
            
            odds = odds_result.fetchall()
            
            if odds:
                print(f"   ✓ Tiene cuotas:")
                for o in odds:
                    print(f"     GL{o[0]}: Over {o[1]} / Under {o[2]}")
            else:
                print(f"   ✗ Sin cuotas")
            
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_botafogo())
