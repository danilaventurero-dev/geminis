#!/usr/bin/env python3
"""
Verificar status de partidos de hoy.
"""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_status():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import get_chile_today, get_chile_day_range_utc, format_chile_datetime, get_chile_now
    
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
    
    now_chile = get_chile_now()
    now_utc = datetime.utcnow()
    today_chile = get_chile_today()
    utc_start, utc_end = get_chile_day_range_utc(today_chile)
    
    print('\n' + '='*80)
    print('VERIFICAR STATUS DE PARTIDOS DE HOY')
    print('='*80 + '\n')
    
    print(f"Hora actual Chile: {now_chile.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    print(f"Hora actual UTC: {now_utc.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Hoy en Chile: {today_chile}\n")
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                league_name,
                home_team,
                away_team,
                fecha,
                status,
                EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - fecha))/3600 as hours_ago
            FROM matches
            WHERE fecha >= :utc_start
            AND fecha <= :utc_end
            AND fecha > (CURRENT_TIMESTAMP + INTERVAL '30 minutes')
            ORDER BY fecha
        """)
        
        result = await session.execute(query, {
            'utc_start': utc_start,
            'utc_end': utc_end
        })
        
        matches = result.fetchall()
        
        print(f"Partidos de hoy ({today_chile}):\n")
        
        for match in matches:
            league = match[0]
            home = match[1]
            away = match[2]
            fecha_utc = match[3]
            status = match[4]
            hours_ago = match[5]
            
            fecha_chile = format_chile_datetime(fecha_utc)
            
            status_emoji = "✓" if status == "FT" else "⏳" if status == "NS" else "🔴"
            
            print(f"{status_emoji} {league}")
            print(f"   {home} vs {away}")
            print(f"   Fecha Chile: {fecha_chile}")
            print(f"   Fecha UTC: {fecha_utc}")
            print(f"   Status: {status}")
            print(f"   Hace: {hours_ago:.1f} horas")
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_status())
