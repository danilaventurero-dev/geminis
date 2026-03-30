#!/usr/bin/env python3
"""
Ver qué partidos encuentra el workflow para hoy.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def test_matches():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import get_chile_today, get_chile_day_range_utc, utc_to_chile
    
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
    
    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)
    
    print('\n' + '='*80)
    print(f'PARTIDOS DE HOY EN CHILE: {today_chile}')
    print('='*80 + '\n')
    
    print(f"Rango UTC: {start_utc} a {end_utc}\n")
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                league_name,
                home_team,
                away_team,
                fecha,
                status
            FROM matches
            WHERE fecha >= :start_utc
            AND fecha <= :end_utc
            AND status = 'NS'
            ORDER BY league_name, fecha
        """)
        
        result = await session.execute(query, {
            'start_utc': start_utc,
            'end_utc': end_utc
        })
        
        matches = result.fetchall()
        
        print(f"Encontrados {len(matches)} partidos:\n")
        
        for match in matches:
            fecha_chile = utc_to_chile(match[3])
            print(f"{match[0]}")
            print(f"  {match[1]} vs {match[2]}")
            print(f"  UTC: {match[3]}")
            print(f"  Chile: {fecha_chile.strftime('%Y-%m-%d %H:%M')}")
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(test_matches())
