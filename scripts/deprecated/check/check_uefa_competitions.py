#!/usr/bin/env python3
"""
Verificar partidos de UEFA Europa League y Conference League.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check():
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
    print('VERIFICAR COMPETICIONES UEFA')
    print('='*80 + '\n')
    
    # Obtener rango de hoy en Chile
    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)
    
    print(f"Fecha Chile: {today_chile}")
    print(f"Rango UTC: {start_utc} → {end_utc}\n")
    
    async with db._get_session() as session:
        # Buscar partidos de hoy con "europa" o "conference"
        query = text("""
            SELECT league_name, home_team, away_team, fecha, status
            FROM matches
            WHERE (league_name ILIKE '%europa%' OR league_name ILIKE '%conference%')
            AND fecha >= :start_utc
            AND fecha <= :end_utc
            ORDER BY league_name, fecha
        """)
        
        result = await session.execute(query, {
            'start_utc': start_utc,
            'end_utc': end_utc
        })
        
        matches = result.fetchall()
        
        if matches:
            print(f"✓ Encontrados {len(matches)} partido(s):\n")
            
            current_league = None
            for match in matches:
                league = match[0]
                home = match[1]
                away = match[2]
                fecha = match[3]
                status = match[4]
                
                if league != current_league:
                    print(f"\n{league}:")
                    current_league = league
                
                print(f"  {home} vs {away}")
                print(f"    Fecha UTC: {fecha} | Status: {status}")
        else:
            print("❌ No hay partidos de Europa League o Conference League para hoy\n")
        
        # Verificar datos históricos
        print('\n' + '='*80)
        print('DATOS HISTÓRICOS')
        print('='*80 + '\n')
        
        query2 = text("""
            SELECT league_name, 
                   COUNT(*) as total,
                   COUNT(CASE WHEN status = 'FT' THEN 1 END) as finished,
                   COUNT(CASE WHEN fecha >= '2025-07-01' THEN 1 END) as season_2025_26
            FROM matches
            WHERE league_name ILIKE '%europa%' OR league_name ILIKE '%conference%'
            GROUP BY league_name
            ORDER BY league_name
        """)
        
        result = await session.execute(query2)
        leagues = result.fetchall()
        
        if leagues:
            for league in leagues:
                print(f"{league[0]}:")
                print(f"  Total partidos: {league[1]}")
                print(f"  Finalizados: {league[2]}")
                print(f"  Temporada 2025-26: {league[3]}")
                print()
        else:
            print("❌ No hay datos históricos de estas competiciones\n")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check())
