#!/usr/bin/env python3
"""Debug por qué faltan partidos."""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
import pytz
from sqlalchemy import text

load_dotenv()

async def debug_matches():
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
    tomorrow_chile = datetime.now(chile_tz).date().replace(day=11)
    
    print(f"Fecha hoy en Chile: {today_chile}")
    print(f"Fecha mañana en Chile: {tomorrow_chile}\n")
    
    async with db._get_session() as session:
        # Buscar los partidos que faltan
        query = text("""
            SELECT league_name, home_team, away_team, 
                   fecha as fecha_utc,
                   (fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago') as fecha_chile,
                   (fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago')::date as date_chile
            FROM matches 
            WHERE (home_team LIKE '%Sarmiento%' OR home_team LIKE '%Newells%' OR home_team LIKE '%Mirassol%')
            ORDER BY fecha
        """)
        result = await session.execute(query)
        
        print("Partidos que deberían estar hoy:")
        for row in result.fetchall():
            print(f"\nLiga: {row[0]}")
            print(f"Partido: {row[1]} vs {row[2]}")
            print(f"Fecha UTC: {row[3]}")
            print(f"Fecha Chile: {row[4]}")
            print(f"Date Chile: {row[5]}")
            print(f"¿Es hoy en Chile?: {row[5] == today_chile}")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(debug_matches())
