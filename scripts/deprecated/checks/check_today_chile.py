#!/usr/bin/env python3
"""Verificar partidos de HOY en hora de Chile."""

import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc, format_chile_datetime
from sqlalchemy import text
load_dotenv()

async def check():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    # Obtener fecha de hoy en Chile
    today_chile = get_chile_today()
    
    # Obtener rango UTC que corresponde al día completo en Chile
    start_utc, end_utc = get_chile_day_range_utc(today_chile)
    
    print(f"\n{'='*80}")
    print(f"PARTIDOS DE HOY EN CHILE ({today_chile})")
    print(f"{'='*80}")
    print(f"Rango UTC: {start_utc} a {end_utc}\n")
    
    async with db._get_session() as session:
        # Buscar partidos en el rango UTC que corresponde a hoy en Chile
        query = text("""
            SELECT m.id, m.home_team, m.away_team, m.league_name, m.fecha, m.status, m.external_id
            FROM matches m
            WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc
            ORDER BY m.fecha
        """)
        result = await session.execute(query, {'start_utc': start_utc, 'end_utc': end_utc})
        matches = result.fetchall()
        
        print(f"Total partidos: {len(matches)}\n")
        
        for m in matches:
            # Convertir fecha UTC a Chile
            fecha_chile = format_chile_datetime(m[4])
            
            # Verificar si tiene odds
            odds_query = text("SELECT COUNT(*) FROM odds_data WHERE match_id = :match_id")
            odds_result = await session.execute(odds_query, {'match_id': str(m[0])})
            odds_count = odds_result.scalar()
            
            odds_status = f"[{odds_count} odds]" if odds_count > 0 else "[NO ODDS]"
            
            print(f"{m[1]} vs {m[2]}")
            print(f"  Liga: {m[3]}")
            print(f"  Fecha Chile: {fecha_chile}")
            print(f"  Fecha UTC: {m[4]}")
            print(f"  Status: {m[5]} | {odds_status}")
            print()
    
    await db.close()

asyncio.run(check())
