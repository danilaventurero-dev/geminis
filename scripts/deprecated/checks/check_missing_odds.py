#!/usr/bin/env python3
import asyncio, os
from datetime import date
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
load_dotenv()

async def check():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    today = date.today()
    
    async with db._get_session() as session:
        print(f"\n{'='*80}")
        print(f"PARTIDOS DE HOY - VERIFICACIÓN DE ODDS")
        print(f"{'='*80}\n")
        
        # Obtener todos los partidos de hoy
        query = text("""
            SELECT m.id, m.home_team, m.away_team, m.league_name, m.external_id, m.status
            FROM matches m
            WHERE m.fecha::date = :today
            ORDER BY m.league_name, m.home_team
        """)
        result = await session.execute(query, {'today': today})
        matches = result.fetchall()
        
        for m in matches:
            match_id = str(m[0])
            
            # Contar odds para este partido
            odds_query = text("""
                SELECT COUNT(*) 
                FROM odds_data 
                WHERE match_id = :match_id
            """)
            odds_result = await session.execute(odds_query, {'match_id': match_id})
            odds_count = odds_result.scalar()
            
            status = "[OK]" if odds_count > 0 else "[NO ODDS]"
            
            print(f"{status} {m[1]} vs {m[2]}")
            print(f"     Liga: {m[3]}")
            print(f"     Match ID: {match_id}")
            print(f"     External ID: {m[4]}")
            print(f"     Status: {m[5]}")
            print(f"     Odds count: {odds_count}")
            print()
    
    await db.close()

asyncio.run(check())
