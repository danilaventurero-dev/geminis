#!/usr/bin/env python3
import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
load_dotenv()

async def check():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    print("\n=== PICKS PENDIENTES DE AYER ===\n")
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                vp.pick_id,
                vp.home_team,
                vp.away_team,
                vp.competition,
                vp.match_date,
                vp.goal_line,
                vp.bet_type,
                vp.result,
                m.status,
                m.home_goals,
                m.away_goals,
                m.external_id
            FROM value_picks vp
            JOIN matches m ON vp.match_id = m.id
            WHERE vp.result IS NULL
            AND vp.match_date::date = '2026-03-12'
            ORDER BY vp.match_date
        """)
        
        result = await session.execute(query)
        picks = result.fetchall()
        
        if not picks:
            print("No hay picks pendientes de ayer\n")
        else:
            print(f"Encontrados {len(picks)} picks pendientes:\n")
            
            for pick in picks:
                print(f"Pick #{pick[0]}: {pick[1]} vs {pick[2]}")
                print(f"  Liga: {pick[3]}")
                print(f"  Fecha: {pick[4]}")
                print(f"  Apuesta: GL{pick[5]} {pick[6].upper()}")
                print(f"  Match Status: {pick[8]}")
                print(f"  Resultado: {pick[9]}-{pick[10]}" if pick[9] is not None else "  Resultado: Sin datos")
                print(f"  External ID: {pick[11]}")
                print()
    
    await db.close()

asyncio.run(check())
