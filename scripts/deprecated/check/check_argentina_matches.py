#!/usr/bin/env python3
import asyncio, os
from datetime import datetime, timezone
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def check():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT')),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD')
    ))
    await db.initialize()
    
    async with db._get_session() as s:
        # Ver todos los partidos de Argentina con sus fechas
        r = await s.execute(text("""
            SELECT home_team, away_team, fecha, 
                   fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Argentina/Buenos_Aires' as fecha_local
            FROM matches 
            WHERE league_name LIKE '%Argentina%'
            AND fecha >= CURRENT_DATE - INTERVAL '1 day'
            AND fecha <= CURRENT_DATE + INTERVAL '1 day'
            ORDER BY fecha
        """))
        
        print("\nPartidos de Argentina (próximos 2 días):")
        print("="*80)
        now_utc = datetime.now(timezone.utc)
        print(f"Hora actual UTC: {now_utc.strftime('%Y-%m-%d %H:%M:%S %Z')}")
        print(f"Fecha actual (DATE): {datetime.now().date()}")
        print("="*80)
        
        for row in r.fetchall():
            fecha_utc = row[2]
            fecha_local = row[3]
            print(f"\n{row[0]} vs {row[1]}")
            print(f"  Fecha UTC: {fecha_utc.strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"  Fecha Argentina: {fecha_local.strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"  DATE(fecha) = {fecha_utc.date()}")
            print(f"  ¿Es hoy según DATE()? {fecha_utc.date() == datetime.now().date()}")
    
    await db.close()

asyncio.run(check())
