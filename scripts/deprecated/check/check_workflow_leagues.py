#!/usr/bin/env python3
"""Verificar qué ligas detecta el workflow."""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
import pytz
from sqlalchemy import text

load_dotenv()

async def check_leagues():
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
    
    # Usar zona horaria de Chile
    chile_tz = pytz.timezone('America/Santiago')
    today_chile = datetime.now(chile_tz).date()
    
    print(f"Fecha hoy en Chile: {today_chile}")
    print(f"Hora actual en Chile: {datetime.now(chile_tz)}\n")
    
    async with db._get_session() as session:
        # Obtener ligas con partidos hoy
        query = text("""
            SELECT DISTINCT league_name 
            FROM matches 
            WHERE (fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago')::date = :today_chile
        """)
        result = await session.execute(query, {'today_chile': today_chile})
        leagues = [row[0] for row in result.fetchall()]
        
        print(f"Ligas con partidos hoy: {len(leagues)}")
        for league in leagues:
            print(f"  - {league}")
        
        # Contar partidos totales
        query2 = text("""
            SELECT COUNT(*) 
            FROM matches 
            WHERE (fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago')::date = :today_chile
        """)
        result2 = await session.execute(query2, {'today_chile': today_chile})
        count = result2.scalar()
        
        print(f"\nTotal partidos hoy: {count}")
        
        # Mostrar todos los partidos
        query3 = text("""
            SELECT league_name, home_team, away_team, 
                   (fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago') as fecha_chile
            FROM matches 
            WHERE (fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago')::date = :today_chile
            ORDER BY fecha_chile
        """)
        result3 = await session.execute(query3, {'today_chile': today_chile})
        
        print("\nPartidos de hoy:")
        for row in result3.fetchall():
            print(f"  {row[0]}: {row[1]} vs {row[2]} - {row[3].strftime('%H:%M')}")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_leagues())
