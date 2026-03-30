#!/usr/bin/env python3
"""
Verificar qué cuotas están guardadas en la DB.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_odds():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import get_chile_today, get_chile_day_range_utc
    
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
    print('CUOTAS GUARDADAS EN BASE DE DATOS')
    print('='*80 + '\n')
    
    today_chile = get_chile_today()
    utc_start, utc_end = get_chile_day_range_utc(today_chile)
    
    async with db._get_session() as session:
        # Obtener partidos de hoy
        matches_query = text("""
            SELECT 
                m.id,
                m.home_team,
                m.away_team,
                m.league_name
            FROM matches m
            WHERE m.status = 'NS'
            AND m.fecha >= :utc_start
            AND m.fecha <= :utc_end
            ORDER BY m.fecha
        """)
        
        result = await session.execute(matches_query, {
            'utc_start': utc_start,
            'utc_end': utc_end
        })
        
        matches = result.fetchall()
        
        print(f"Partidos de hoy: {len(matches)}\n")
        
        for match in matches:
            match_id = match[0]
            home = match[1]
            away = match[2]
            league = match[3]
            
            # Buscar cuotas para este partido
            odds_query = text("""
                SELECT 
                    goal_line,
                    over_odds,
                    under_odds,
                    bookmaker,
                    odds_type
                FROM odds_data
                WHERE match_id = :match_id
                ORDER BY goal_line
            """)
            
            odds_result = await session.execute(odds_query, {'match_id': str(match_id)})
            odds = odds_result.fetchall()
            
            if odds:
                print(f"✓ {league}")
                print(f"  {home} vs {away}")
                print(f"  Match ID: {match_id}")
                for o in odds:
                    print(f"    GL{o[0]}: Over {o[1]} / Under {o[2]} ({o[3]}, {o[4]})")
                print()
            else:
                print(f"✗ {league}")
                print(f"  {home} vs {away}")
                print(f"  Match ID: {match_id}")
                print(f"  SIN CUOTAS")
                print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_odds())
